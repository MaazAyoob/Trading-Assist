## Summary
Describe the purpose of this Pull Request and link any related issue.

## Type of Change
- [ ] Bug fix
- [ ] New feature / UI enhancement
- [ ] Quantitative research / diagnostic improvement
- [ ] Documentation / repository hygiene
- [ ] Test coverage

## Verification Performed
- [ ] Backend tests (`pytest tests/unit -v` or `pytest tests -v`)
- [ ] Frontend TypeScript check (`cd frontend && npx tsc --noEmit`)
- [ ] Frontend production build (`cd frontend && npm run build`)

## Research & Security Checklist
- [ ] No real API keys, tokens, `.env` files, or `.db` files included
- [ ] Causal / non-repainting invariants preserved (no future candle leakage)
- [ ] `NO_TRADE` and `SHADOW / ANALYSIS ONLY` boundaries preserved
- [ ] Documentation updated where behavior or configuration changed
