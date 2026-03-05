How to run ?

pip install -r requirements.txt
python3 -m streamlit run app.py

Mechanism:


1. Extraction Report:

Key decisions: 

For handling the response of the AI model, we have created a custom class called `ReportResponse` that has three attributes: `answer`, `reasoning`, and `sources`.
The sources will have citation from the LLM itself .

Modular Extraction Architecture
The Problem: Commercial leases are large; extracting 100+ fields in one LLM call hits output token limits and degrades accuracy.
The "Grouped" Solution: The extraction is split into 5 logical segments (Parties, Dates, Options, Insurance, Metadata).
Decoupled Logic: Prompts and JSON Schemas are stored in Google Cloud Storage (GCS). This allows updating the "extraction logic" without rebuilding the Docker image or redeploying the app.
Strict UI Feedback: Uses st.progress to show real-time extraction status across the 5 segments.
Quota Management: Implements a 15-second cooldown between segments to handle Vertex AI's rapid-fire API limits.

2. Chat :

Key decisions: 

There were quite a few mechanism on what to choose what to not 
What I went ahead and what I did not went ahead and why 

i. to send whole document to Gemini for each chat question, I did not went ahead with this as it was not efficient and it was not scalable.

ii. To embed the document and send the document id to Gemini for each chat question, but the problem is while finding the nearest or top 2 3 chunks we might have alot of irrelevant data which again could cause overload of data. one drawback also I thought could be that if a content is split across 2 3 pages then a relevancy for page 2 would be high and then might happen that 4 5 1 6 would be the nearest chunks so we might loose relevancy

iii. I chose to go ahead with the approach of embedding 1000 chunk size, because In the smaller localized information document like the lease or entity documents we have data split across sections and It is very important to keep track of those sections and their relevance to the question asked. 
this approach also follows an overlap of 20% to avoid loss of previous page ending and next page starting content.

RAG (Retrieval Augmented Generation) Deep Dive
Hybrid Chunking: Uses a "Section-First" split. It identifies "Article" or "Section" headers first to keep logical units together, then applies fixed-size 1000-char chunking.
20% Contextual Overlap: 200-character overlap ensures that if a sentence is split across two chunks, the LLM still "sees" the beginning/end in both blocks.
Vector Engine: FAISS (Facebook AI Similarity Search) using IndexFlatL2 for micro-second retrieval.
Dual-Region Model Strategy:
Retriever: text-embedding-004 .
Generator: gemini-3.1-pro-preview.
The "Citation Map": Every vector in FAISS is tied to a chunk_id. After finding the "nearest" vectors, the system performs a reverse-lookup in a metadata dictionary to instantly find the exact Page and Section.

Issues which might occur with this approach:

1. This will only support digital documents. 
    If we want to support OCR too then there are tools like Azure OCR or LLAMAParse 

2. While 20% overlap helps, 1000-character chunks are relatively small for complex legal clauses. If a single "Late Fee" rule spans two pages and includes 5 different sub-conditions, the vector search might only grab 4 of those 5 chunks.

3. stateless : because we only have the state of the document and not the history/chat context. 

4. K is 5, if the points are too many like lease is split across 20 different chunks, we might not be able to fetch all 

Latency Issue and how it could be fixed:
1. chat and extracton could run in parallel (Currently running serially because if multiple requests are sent in same minute then in the free plan we will be rate limited by 429 error code)
2. chat could stream response and we could use smaller model for chat since relevancy is more on RAG part.
3. we can run all the 5 prompts simultaneously. limited by the rate limit on the current plan.