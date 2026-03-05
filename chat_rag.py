import pdfplumber
import re
import faiss
import numpy as np
import vertexai
from vertexai.language_models import TextEmbeddingInput, TextEmbeddingModel
from google.oauth2 import service_account

class PageAwareRAGPipeline:
    def __init__(self, key_path, project_id, location="us-central1"):
        """Initialize the embedding model and FAISS index."""
        self.project_id = project_id
        self.location = location
        self.credentials = service_account.Credentials.from_service_account_file(key_path)
        vertexai.init(project=project_id, location=location, credentials=self.credentials)
        self.embedding_model = TextEmbeddingModel.from_pretrained("text-embedding-004")
        
        # FAISS index (Dimension for text-embedding-004 is 768)
        self.dimension = 768 
        self.index = faiss.IndexFlatL2(self.dimension)
        
        # Metadata storage
        self.chunk_metadata = {}
        self.next_chunk_id = 0

    def extract_text_with_metadata(self, pdf_path):
        """
        Extract text from PDF page by page.
        Returns a list of dicts: [{'page': int, 'text': str}, ...]
        """
        pages_content = []
        with pdfplumber.open(pdf_path) as pdf:
            for i, page in enumerate(pdf.pages):
                text = page.extract_text()
                if text:
                    pages_content.append({
                        "page": i + 1,  # 1-indexed page numbers
                        "text": text
                    })
        return pages_content

    def chunk_document(self, pages_content, max_chunk_size=1000, overlap=200):
        """
        Chunk by section boundaries, and then to fixed sizes with overlap.
        Preserves start/end page metadata for every chunk.
        """
        # First, flatten into a single string but keep track of where pages start/end by index
        full_text = ""
        page_char_map = [] # stores (start_char_idx, end_char_idx, page_number)

        current_idx = 0
        for p in pages_content:
            text = p["text"]
            start_idx = current_idx
            
            # Add implicit newlines between pages if not present
            if not text.endswith("\n"):
                text += "\n"
                
            full_text += text
            end_idx = current_idx + len(text)
            
            page_char_map.append((start_idx, end_idx, p["page"]))
            current_idx = end_idx

        # Define Regex for section boundaries (Article X, Section X, Exhibit X, etc.)
        section_regex = re.compile(r'\n(?=(?:Article|Section|Exhibit|Annexure)\s+[0-9A-Z]+)', re.IGNORECASE)
        sections = section_regex.split(full_text)
        
        # Re-attach split points if any
        parsed_sections = []
        current_pos = 0
        for sec in sections:
            sec_len = len(sec)
            parsed_sections.append({
                "text": sec.strip(),
                "start_char": current_pos,
                "end_char": current_pos + sec_len
            })
            current_pos += sec_len

        def get_page_for_char(char_idx):
            for start, end, page in page_char_map:
                if start <= char_idx < end:
                    return page
            # Fallback for the very end of document
            if page_char_map and char_idx >= page_char_map[-1][1]:
                return page_char_map[-1][2]
            return 1

        chunks = []
        
        for sec in parsed_sections:
            sec_text = sec["text"]
            sec_start_char = sec["start_char"]
            
            if not sec_text:
                continue

            # Attempt to extract a section title for metadata
            first_line = sec_text.split('\n')[0][:100] # just grab up to 100 chars
            
            # Further split section into smaller overlapping chunks if it's too large
            start = 0
            while start < len(sec_text):
                end = min(start + max_chunk_size, len(sec_text))
                
                # Try to break at a newline or period if possible, unless we are trapped
                if end < len(sec_text):
                    last_newline = sec_text.rfind('\n', start, end)
                    if last_newline > start + (max_chunk_size // 2):
                        end = last_newline + 1
                    else:
                        last_period = sec_text.rfind('. ', start, end)
                        if last_period > start + (max_chunk_size // 2):
                            end = last_period + 2

                chunk_text = sec_text[start:end].strip()
                
                if chunk_text:
                    global_start_char = sec_start_char + start
                    global_end_char = sec_start_char + end
                    
                    page_start = get_page_for_char(global_start_char)
                    page_end = get_page_for_char(global_end_char - 1) # -1 because end is exclusive

                    chunk_obj = {
                        "chunk_id": self.next_chunk_id,
                        "text": chunk_text,
                        "page_start": page_start,
                        "page_end": page_end,
                        "section": first_line,
                        # Line numbers are trickier across a whole PDF, but we can store character offsets as a proxy
                        "line_start": global_start_char, 
                        "line_end": global_end_char
                    }
                    
                    chunks.append(chunk_obj)
                    self.chunk_metadata[self.next_chunk_id] = chunk_obj
                    self.next_chunk_id += 1
                
                start = end - overlap if end < len(sec_text) else len(sec_text)

        return chunks

    def build_faiss_index(self, chunks):
        """
        Embed the raw text of chunks and add to FAISS.
        """
        if not chunks:
            return
            
        texts_to_embed = [chunk["text"] for chunk in chunks]
        
        # Vertex AI effectively batches embedding requests, but we'll do it safely in chunks of 100 to avoid limits
        batch_size = 100
        all_embeddings = []
        
        for i in range(0, len(texts_to_embed), batch_size):
            batch = texts_to_embed[i:i + batch_size]
            inputs = [TextEmbeddingInput(text, "RETRIEVAL_DOCUMENT") for text in batch]
            embeddings = self.embedding_model.get_embeddings(inputs)
            all_embeddings.extend([emb.values for emb in embeddings])
            
        embeddings_np = np.array(all_embeddings).astype('float32')
        
        # Add to FAISS
        self.index.add(embeddings_np)
        
    def retrieve_chunks(self, query, top_k=5):
        """
        Embed query, search FAISS, and return retrieved chunks with [Page X] markers injected.
        """
        if self.index.ntotal == 0:
            return []
            
        # Embed query
        query_input = [TextEmbeddingInput(query, "RETRIEVAL_QUERY")]
        query_embedding = self.embedding_model.get_embeddings(query_input)[0].values
        query_embedding_np = np.array([query_embedding]).astype('float32')
        
        # Search FAISS
        distances, indices = self.index.search(query_embedding_np, top_k)
        
        retrieved = []
        for idx in indices[0]:
            if idx != -1 and idx in self.chunk_metadata:
                chunk_meta = self.chunk_metadata[idx]
                
                # Format page markers
                if chunk_meta['page_start'] == chunk_meta['page_end']:
                    page_marker = f"[Page {chunk_meta['page_start']}]"
                else:
                    page_marker = f"[Page {chunk_meta['page_start']}-{chunk_meta['page_end']}]"
                
                # Inject marker and capture metadata
                retrieved.append({
                    "chunk_id": chunk_meta["chunk_id"],
                    "formatted_text": f"{page_marker} {chunk_meta['text']}",
                    "section": chunk_meta['section'],
                    "page_start": chunk_meta['page_start'],
                    "page_end": chunk_meta['page_end']
                })
                
        return retrieved

    def generate_chat_response(self, query, retrieved_chunks, generation_model="gemini-3.1-pro-preview"):
        """
        Run the final prompt against Gemini asking for schema compliance.
        """
        import json
        from vertexai.generative_models import GenerativeModel, GenerationConfig
        
        context_str = "\n\n".join([
            f"--- Chunk ID: {c['chunk_id']} ---\n{c['formatted_text']}" 
            for c in retrieved_chunks
        ])
        
        prompt = f"""
        You are a highly precise legal lease abstraction assistant.
        Answer the following user query based strictly on the provided context chunks.
        
        Important Rules:
        1. Rely ONLY on the context blocks provided below. If you don't know the answer, say so.
        2. You MUST cite your source by outputting the specific `chunk_id` integer(s) that provided the answer.
        3. Explain your reasoning in the 'justification' field.
        
        Context Data:
        {context_str}
        
        User Query:
        {query}
        """
        
        response_schema = {
            "type": "OBJECT",
            "properties": {
                "output": {"type": "STRING", "description": "The direct answer to the user's question."},
                "justification": {"type": "STRING", "description": "Your step-by-step reasoning based on the text."},
                "citations": {
                    "type": "ARRAY", 
                    "items": {"type": "INTEGER"},
                    "description": "A list of the integer chunk IDs you used to form the answer."
                }
            },
            "required": ["output", "justification", "citations"]
        }
        
        # We need to temporarily switch the vertex location back to global for Gemini 3.1 Pro, 
        # since it is not fully supported in us-central1 yet.
        import vertexai
        import time
        from google.api_core import exceptions as google_exceptions
        
        vertexai.init(project=self.project_id, location="global", credentials=self.credentials)
        model = GenerativeModel(generation_model)
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                response = model.generate_content(
                    prompt,
                    generation_config=GenerationConfig(
                        response_mime_type="application/json",
                        response_schema=response_schema
                    )
                )
                break # Success
            except (google_exceptions.TooManyRequests, google_exceptions.ResourceExhausted) as e:
                if attempt < max_retries - 1:
                    time.sleep(15) # Wait 15 seconds before retrying due to strict quotas
                else:
                    raise e
        
        # Switch vertex location back to us-central1 for future embedding calls
        vertexai.init(project=self.project_id, location=self.location, credentials=self.credentials)
        
        # Parse output and resolve chunk IDs
        try:
            result = json.loads(response.text)
            
            # Resolve citations
            resolved_citations = []
            for cid in result.get("citations", []):
                if cid in self.chunk_metadata:
                    meta = self.chunk_metadata[cid]
                    pages = f"Page {meta['page_start']}" if meta['page_start'] == meta['page_end'] else f"Pages {meta['page_start']}-{meta['page_end']}"
                    resolved_citations.append(f"{pages} (Section: '{meta['section'][:30]}...')")
            
            result["resolved_sources"] = list(set(resolved_citations)) # Deduplicate
            return result
            
        except json.JSONDecodeError:
            return {
                "output": "Failed to parse model output.",
                "justification": "JSON Decode Error.",
                "citations": [],
                "resolved_sources": []
            }
