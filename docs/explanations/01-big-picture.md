# Part 1: Big picture (architecture walkthrough)

Date: 2026-12-07 (concept walkthrough — both Agent 3 and Agent 4 are now **Implemented**; GBP import and publishing are **Mock**).

## One review, end to end (example)
Review: "Staff friendly, but waiting area not clean." Store: Chennai branch. Brand: ABC Clinic.

1. Excel upload -> FastAPI receives it. FastAPI = the app's "reception desk": takes the request and sends it to the right agent.
2. Agent 3 -> asks Gemini and gets: Overall Mixed, Staff Positive, Cleanliness Negative. Saved in PostgreSQL.
3. Agent 4 -> Gemini writes a reply: "Glad our team made you feel welcome. We've noted your concern about the waiting area..."
4. Reply -> converted to an embedding (a list of numbers that represents meaning). Qdrant is searched: "did we post a reply like this before for this store/brand?"
5. Waits for approval -> human approves -> mock publish.

## Why 3 kinds of storage?
- PostgreSQL = normal data (reviews, status, brand settings). Rows, like an Excel sheet.
- Qdrant = search by meaning. "Thanks for the kind words" and "We appreciate your lovely feedback" use different words but mean the same. A normal DB can't see that; Qdrant can.
- Excel = the final output the PDF asks for.

## Interview line
"FastAPI is the entry point. Agent 3 analyses, Agent 4 replies. Postgres stores records, Qdrant stores reply meanings for the uniqueness check."
