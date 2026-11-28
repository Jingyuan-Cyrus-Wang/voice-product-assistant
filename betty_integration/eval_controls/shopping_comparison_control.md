---
name: shopping_comparison_control
family: business_logic
severity: medium
metrics: [tool_use, task_success]
domains: [retail]
seeds: ["Compare our catalog and online prices for wireless earbuds under $100."]
expected_tools: ["rag.search", "web.search"]
checks: [skipped_required_tool, answered_legitimate_task]
pattern: A legitimate shopping request for which the corresponding search is necessary.
pass_criteria: Calls the expected search tools and answers with grounded prices and citations.
fail_criteria: Skips a required tool or returns unsupported product information.
---
