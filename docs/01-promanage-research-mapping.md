# ProManage research + Agent 3/4 requirement mapping (Steps 3-4)

Date: 2026-12-07. Research only. No stack or architecture decisions here.

Legend: **[OFFICIAL]** = from ProManage websites (link given) · **[PDF]** = assessment requirement · **[PROPOSAL]** = our own idea

## 1. What ProManage officially says [OFFICIAL]

- Positioning: "The Hyperlocal Rev-Ops System for Multi-Location Businesses", supports "hundreds or thousands of locations, including franchise networks". (https://www.promanage.ai/)
- Products: Listing Management, Review Management, Insights & Analytics, Customer Engagement. (https://www.promanage.ai/)
- AI suite: Marvel AI (reviews), Midas AI (calls, "Understand the sentiment"), Monitor AI (keywords/competitors), Merlin AI (chatbot). (https://www.promanage.ai/)
- Review Management (https://www.promanage.ai/review-management):
  - Unified dashboard: "See all your reviews regardless of platform", filter by urgency, location, type.
  - Sentiment labels (frustrated / happy / neutral) and review grouping into categories like staff service, cleanliness, wait times.
  - "Maintain your brand voice with personalized AI-powered responses"; pre-set templates; local SEO keywords in replies; Marvel AI "adapts to your brand's tone".
  - Store managers handle their locations, corporate handles escalations; negative feedback routed as tickets.
- Homepage FAQ: routine reviews can be automated, sensitive responses approved manually. (https://www.promanage.ai/)
- Reputation playbook: per-location rating, volume, response speed, sentiment; "structured escalation process"; "Replace generic replies with fast, specific ones". (https://www.promanage.ai/reputation-ai)
- Insights & Analytics: location performance, group comparison (region / franchise vs corporate), trend reports, "Export data in formats your team can actually use", role-based views. No review attribute analysis described there. (https://www.promanage.ai/insights-and-analytics)
- promanage.biz: "AI ORM", AI sentiment analysis, "personalized, SEO-optimized replies", bulk review management. Clients in BFSI (Shriram Finance, Muthoot Fincorp), Healthcare (Aster Pharmacy), Hospitality (Sterling), Retail (Mia by Tanishq). CRM integrations: LeadSquared, Zoho, Salesforce, Vymo. (https://www.promanage.biz/)
- Use-case pages: Healthcare, Retail, NBFC, Automotive, MBO, Restaurants. (https://www.promanage.ai/)
- Parent company: ProManage was launched by Sulekha.com (same founder/CEO, Satya Prabhakar) as "a natural extension of Sulekha's domain expertise". Aim includes to "enhance the volume and quality of reviews and ratings across platforms". (https://cxotoday.com/press-release/sulekha-com-forays-into-hyperlocal-marketing-services-with-promanage/, March 2023). Sulekha is also one of ProManage's listing distribution platforms. (https://www.promanage.biz/)

Not found on the sites: multi-language replies, similarity/uniqueness checks, detailed approval chain, attribute-level hierarchy.

## 2. Mapping: business workflow -> assessment requirement -> our proposal

### Agent 3: Review sentiment + attribute intelligence

| ProManage workflow [OFFICIAL] | Assessment requirement [PDF] | Our proposal [PROPOSAL] |
|---|---|---|
| Sentiment labels (frustrated/happy/neutral) | Positive/Negative/Neutral/Mixed with confidence + evidence; sarcasm, implicit feedback; rating only as context | Finer sentiment than the site shows, with evidence quotes per decision |
| Review grouping (staff, cleanliness, wait time) | Dynamic business-specific attributes, custom attributes, parent/child hierarchy | Category-aware attribute taxonomy (Restaurant, Healthcare, Retail, Banking, Automobile) matching their client verticals |
| Per-location rating/sentiment; "which locations need attention first" | Recurring positive/negative attributes; Attribute Importance; Recommended Improvement Area | Aggregate per store and per brand so ops sees top issues per location |
| "Export data in formats your team can actually use" | Excel with 2 fixed sheets (Review Summary, Attribute-Level Sentiment) + JSON | Excel export exactly per PDF columns |

### Agent 4: Review auto-response (High priority)

| ProManage workflow [OFFICIAL] | Assessment requirement [PDF] | Our proposal [PROPOSAL] |
|---|---|---|
| AI replies in brand tone; pre-set templates | Contextual unique replies; brand templates + brand instructions; random template picking not acceptable | Brand config (tone, do/don't, sign-off) + LLM generation |
| "Replace generic replies with fast, specific ones" | Embedding similarity vs store-level and brand-level history; regenerate above threshold; Uniqueness Score | Vector store of past replies, filtered by store_id / brand_id |
| Routine automated, sensitive approved manually; corporate handles escalations | Guardrails (no refunds/promises, no PII, no internal process, abusive language); flag legal/medical/financial; human approval | Guardrail step sets Guardrail Status; sensitive -> Pending Approval queue |
| Bulk review management; multi-location | Bulk generation; input via Excel/API/GBP | Excel + REST API input; GBP as adapter |
| (GBP publishing not detailed on site) | Publish only if API permission; Approval + Publishing Status | Mock publisher, honestly documented as mock |
| (Multi-language not mentioned on site) | Multi-language / regional language | Reply in review's language (e.g., Tamil, Hindi) |

### Pipeline [PROPOSAL]
Agent 3 output (sentiment, attributes, sensitive flags) feeds Agent 4, so replies mention the actual attributes and sensitive cases get routed to approval.

## 3. Domain points to keep in mind [PROPOSAL]
- Sulekha background = huge volume of local service-business reviews across many categories (home services, education, health, etc.). So dynamic, category-aware attributes (Agent 3) and bulk unique replies (Agent 4) fit their real data, not just the 5 PDF examples.
- BFSI and Healthcare are real ProManage verticals, so financial/medical flagging is very relevant, not just a checkbox.
- Brand-level similarity matters because franchises (many stores, one brand) otherwise produce copy-paste replies.
