# frontend

Rules for frontend work. (React 19 + React Flow v12 + Vite + Tailwind v4)

## Minimize useEffect

- Load data with router loaders/actions, not `useEffect`.
- Keep polling effects in one place. Don't add new ones.
- Compute derived values during render instead of syncing them with `useEffect`.
- Use `useEffect` only when genuinely synchronizing with an external system.

## Minimize state

- If a value can be computed from other values, don't store it as state.
- Don't copy server data into component state; use the loaded data directly.
- Keep state close to where it's used. Don't lift it up unnecessarily.
- Don't split into many states what can be a single one.
