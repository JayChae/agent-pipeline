// "+ 새 파이프라인" CTA — 파이프라인 목록·로그 헤더·빈 상태 여러 곳이 공유한다(중복 제거).
import { Link } from "react-router-dom";
import { PlusIcon } from "lucide-react";

import { Button } from "@/components/ui/button";

export default function NewPipelineButton() {
  return (
    <Button asChild>
      <Link to="/editor/new">
        <PlusIcon /> 새 파이프라인
      </Link>
    </Button>
  );
}
