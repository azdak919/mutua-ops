# Mutua Bots
#
# Auto-discovers all *_BOT.md files under MUTUA_JURISDICTIONS_ROOT/ and processes
# each jurisdiction independently. Adding a new jurisdiction requires only
# dropping a _BOT.md file in the appropriate folder — no code changes needed.
#
# Entry points:
#   concordance_bot.py           — monitors cooperative/corporate law changes
#   language_compliance_bot.py   — monitors language law changes
#   intent_propagation_bot.py    — top-down / bottom-up / lateral intent RFCs
#   bot_utils.py                 — shared utilities (discovery, state, RFC, gh)
