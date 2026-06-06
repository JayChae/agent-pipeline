"""노드 설정(node.data dict) 하나를 받아 pydantic-ai Agent 1개로 만드는 공장.

설계 근거: Architecture.md §4(노드)·§7(agent_factory 규칙·NodeDeps 코드).
역할(추출/생성/검토)은 노드 타입이 아니라 **프롬프트 + 출력 스키마**로만 구분한다.
"""

import json
from dataclasses import dataclass, field
from typing import Any

import jsonschema
from pydantic_ai import Agent, ModelRetry, RunContext, StructuredDict


@dataclass
class NodeDeps:
    """에이전트에 넘기는 데이터(입력·상류 출력)를 담는 한 통로.

    "역할은 프롬프트, 데이터는 deps"로 분리한다(§7). 프롬프트 문자열에 데이터를
    박지 않고, 아래 inject_context가 deps를 읽어 사람이 읽기 좋은 블록으로 만든다.
    질문지는 input_schema의 한 인스턴스일 뿐 — 엔진은 "질문지"를 모른다.
    """

    inputs: dict[str, Any]          # {fieldId: value} — 질문지 답변은 이것의 한 종류
    input_schema: list[dict]        # [{id, label, type, required}] — Input 노드가 소유
    upstream: dict[str, dict | str] = field(default_factory=dict)  # {nodeLabel: 출력(dict 또는 텍스트str)}


def build_agent(data: dict) -> Agent:
    """node.data dict 1개 → 설정된 Agent. (모델/프롬프트/출력스키마/재시도/입력필터)"""
    model = data["model"]
    # bare 'openai:'는 deprecated(§7) → 명확한 접두사만 허용하고 일찍 막는다.
    if model.startswith("openai:"):
        raise ValueError("'openai:' 대신 'openai-chat:' 또는 'openai-responses:'를 쓰세요")

    # outputSchema가 None·빈dict({})·빈문자열이면 "스키마 없음" = 순수 텍스트(str) 출력(§4).
    schema = data.get("outputSchema") or None
    field_id = data.get("fieldId")               # 있으면 그 입력 필드만, 없으면 전체

    # 스키마가 있으면: 빌드 시점에 한 번 검증하고 검사기를 1번만 컴파일해 재사용한다.
    # (재시도마다 jsonschema.validate가 검사기를 새로 만드는 낭비 방지)
    validator = None
    if schema:
        if not isinstance(schema, dict):
            raise ValueError("outputSchema는 JSON 객체(dict)여야 합니다")
        if schema.get("type") != "object":
            # StructuredDict도 object가 아니면 거부하지만, 우리 메시지로 먼저 명확히 알린다.
            raise ValueError("outputSchema의 최상위 'type'은 'object'여야 합니다")
        try:
            jsonschema.Draft202012Validator.check_schema(schema)   # 스키마 자체가 올바른가
        except jsonschema.SchemaError as e:
            raise ValueError(f"outputSchema가 올바른 JSON 스키마가 아닙니다: {e.message}")
        validator = jsonschema.Draft202012Validator(schema)        # 한 번만 컴파일
        output_type = StructuredDict(
            schema,
            name="Output",                       # 툴 이름은 제공자 charset 제약이 있어 안전한 상수 유지
            description=data.get("systemPrompt") or None,  # 역할 설명을 모델에 전달(특히 fan-in 식별)
        )
    else:
        output_type = str

    agent = Agent(
        model,
        deps_type=NodeDeps,
        output_type=output_type,
        system_prompt=data.get("systemPrompt", ""),   # 역할(task) = 정적 프롬프트
        retries=data.get("retries", 1),               # output_validator 실패 시 재시도 한도
        # 모델(프로바이더) 확인을 '실행 시점'으로 미룬다 → 빌드 단계에서 API 키를
        # 요구하지 않아 키 없이 단위 검증(TestModel/override) 가능(§12). 잘못된 모델
        # 문자열은 실제 run 때 명확한 에러로 드러난다.
        defer_model_check=True,
    )

    @agent.system_prompt
    def inject_context(ctx: RunContext[NodeDeps]) -> str:
        """deps(입력·상류 출력)를 사람이 읽기 좋은 블록으로 주입(§7)."""
        d = ctx.deps
        fields = d.input_schema
        if field_id:                                 # 입력 필터: 이 필드 하나만
            fields = [f for f in fields if f.get("id") == field_id]
        lines = ["[입력]"]
        for f in fields:
            fid = f.get("id")
            label = f.get("label") or fid or "(이름 없음)"   # label 없으면 id, 그것도 없으면 placeholder
            raw = d.inputs.get(fid, "(미입력)")
            # 문자열은 따옴표 없이 그대로(사람이 쓴 답), 그 외(숫자·불리언·json 객체)만 JSON 직렬화.
            value = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
            lines.append(f"- {label}: {value}")
        if d.upstream:                               # 앞 노드 출력(fan-in이면 여러 개)
            lines.append("\n[이전 단계 결과]")
            for label, out in d.upstream.items():
                lines.append(f"- {label}: {json.dumps(out, ensure_ascii=False)}")
        return "\n".join(lines)

    if validator is not None:
        @agent.output_validator
        def validate_output(ctx: RunContext[NodeDeps], output: dict) -> dict:
            """컴파일된 검사기로 모델 출력을 검증, 틀리면 ModelRetry로 다시 시키기(§4)."""
            try:
                validator.validate(output)
            except jsonschema.ValidationError as e:  # 모델이 틀린 경우만 재시도
                raise ModelRetry(f"출력이 스키마와 맞지 않습니다: {e.message}")
            return output

    return agent
