import streamlit as st
import tempfile
import os
import json
import time
from test_vertex_ai import download_gcs_text
from convert_to_csv import json_to_csv
import vertexai
from vertexai.generative_models import GenerativeModel, GenerationConfig, Part
from google.oauth2 import service_account

# Streamlit Page Configuration
st.set_page_config(
    page_title="Lease Abstraction AI",
    page_icon="📄",
    layout="wide"
)

st.title("📄 AI Lease Abstraction Service")
st.markdown("Upload a commercial real estate lease document (PDF) to automatically extract a structured CSV lease summary.")

# Global Configuration
KEY_PATH = "sylvan-terra-478220-g2-e320a065e94b.json"
PROJECT_ID = "sylvan-terra-478220-g2"
LOCATION = "global"
BUCKET_NAME = "testing-bucket-brc"

def process_document(pdf_path):
    # Initialize Vertex AI
    credentials = service_account.Credentials.from_service_account_file(KEY_PATH)
    vertexai.init(project=PROJECT_ID, location=LOCATION, credentials=credentials)
    model = GenerativeModel("gemini-3.1-pro-preview")

    groups = [
        "01_parties_and_dates",
        "02_options_and_sublease",
        "03_financials",
        "04_insurance_and_misc",
        "05_metadata"
    ]

    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()
    pdf_part = Part.from_data(data=pdf_bytes, mime_type="application/pdf")

    final_json_response = {}
    
    # Create a progress bar in the UI
    progress_bar = st.progress(0)
    status_text = st.empty()

    for idx, group in enumerate(groups):
        status_text.text(f"Processing ({idx+1}/{len(groups)}): Extracting {group.replace('_', ' ').title()}...")
        
        prompt_blob = f"splits/prompt_{group}.txt"
        schema_blob = f"splits/schema_{group}.json"
        
        # Pull Prompt and schema from GCS
        prompt_text = download_gcs_text(BUCKET_NAME, prompt_blob, credentials)
        schema_text = download_gcs_text(BUCKET_NAME, schema_blob, credentials)
        response_schema = json.loads(schema_text)
        
        # Query Gemini
        try:
            response = model.generate_content(
                [pdf_part, prompt_text],
                generation_config=GenerationConfig(
                    response_mime_type="application/json",
                    response_schema=response_schema
                )
            )
            chunk_json = json.loads(response.text)
            final_json_response.update(chunk_json)
        except Exception as e:
            st.error(f"Failed to process section {group}. Error: {e}")
            
        progress_bar.progress((idx + 1) / len(groups))
        
        # Sleep to avoid Vertex 429 quota limits (since we make 5 rapid calls in a row)
        if idx < len(groups) - 1:
            time.sleep(15)

    status_text.text("Extraction Complete! Generating CSV...")
    
    # Save the JSON and generate CSV locally
    json_path = "temp_extracted.json"
    csv_path = "temp_summary.csv"
    
    with open(json_path, "w") as f:
        json.dump(final_json_response, f, indent=2)
        
    json_to_csv(json_path, csv_path)
    return csv_path

# File Upload Section
uploaded_file = st.file_uploader("Upload Lease Document (PDF)", type=["pdf"])

if 'app_csv_data' not in st.session_state:
    st.session_state.app_csv_data = None
    st.session_state.app_filename = None
if 'rag_pipeline' not in st.session_state:
    st.session_state.rag_pipeline = None
if 'extraction_complete' not in st.session_state:
    st.session_state.extraction_complete = False

if uploaded_file is not None:
    # Reset state if a new file is uploaded
    if 'current_file' not in st.session_state or st.session_state.current_file != uploaded_file.name:
        st.session_state.extraction_complete = False
        st.session_state.app_csv_data = None
        st.session_state.app_filename = None
        st.session_state.rag_pipeline = None
        st.session_state.messages = []
        st.session_state.current_file = uploaded_file.name

    st.info(f"Document '{uploaded_file.name}' loaded successfully.")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("1. Extract Lease Summary")
        if st.button("Start AI Extraction"):
            with st.spinner("Initializing AI pipeline..."):
                with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                    tmp.write(uploaded_file.getvalue())
                    tmp_path = tmp.name

                csv_output_path = process_document(tmp_path)
                os.remove(tmp_path)
                
            st.success("Extraction Completed Successfully!")
            st.session_state.extraction_complete = True
            
            with open(csv_output_path, "rb") as f:
                st.session_state.app_csv_data = f.read()
                st.session_state.app_filename = f"lease_summary_{uploaded_file.name}.csv"
            st.rerun()
                
        if st.session_state.app_csv_data is not None:
            st.download_button(
                label="⬇️ Download Lease Summary (CSV)",
                data=st.session_state.app_csv_data,
                file_name=st.session_state.app_filename,
                mime="text/csv"
            )

    with col2:
        if st.session_state.extraction_complete:
            st.subheader("2. Chat with Document")
            if st.session_state.rag_pipeline is None:
                if st.button("Build Search Index"):
                    with st.spinner("Parsing pages, chunking, and embedding..."):
                        from chat_rag import PageAwareRAGPipeline
                        pipeline = PageAwareRAGPipeline(KEY_PATH, PROJECT_ID, "us-central1")
                        
                        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                            tmp.write(uploaded_file.getvalue())
                            tmp_path = tmp.name
                            
                        # 1. Extract
                        pages_content = pipeline.extract_text_with_metadata(tmp_path)
                        
                        # 2. Chunk
                        chunks = pipeline.chunk_document(pages_content)
                        
                        # 3. Embed
                        pipeline.build_faiss_index(chunks)
                        
                        os.remove(tmp_path)
                        st.session_state.rag_pipeline = pipeline
                        st.rerun()
            
            if st.session_state.rag_pipeline is not None:
                st.success("Search index active! Ask a question below.")
                
                if "messages" not in st.session_state:
                    st.session_state.messages = []
                    
                # Display chat messages via an expander/container constraint to fit column nicely
                chat_container = st.container(height=400)
                with chat_container:
                    for message in st.session_state.messages:
                        with st.chat_message(message["role"]):
                            st.markdown(message["content"])
                            if "sources" in message and message["sources"]:
                                st.caption(f"Sources: {', '.join(message['sources'])}")

                # Chat input
                if prompt := st.chat_input("E.g. What is the late fee policy?"):
                    # Add user message
                    st.session_state.messages.append({"role": "user", "content": prompt})
                    with chat_container:
                        with st.chat_message("user"):
                            st.markdown(prompt)

                    # Generate AI response
                    with chat_container:
                        with st.chat_message("assistant"):
                            with st.spinner("Searching document..."):
                                pipeline = st.session_state.rag_pipeline
                                retrieved_chunks = pipeline.retrieve_chunks(prompt, top_k=5)
                                
                                if not retrieved_chunks:
                                    st.markdown("Could not find relevant information in the document.")
                                    st.session_state.messages.append({"role": "assistant", "content": "Could not find relevant information."})
                                else:
                                    raw_result = pipeline.generate_chat_response(prompt, retrieved_chunks)
                                    
                                    answer_text = raw_result.get("output", "Error generating response.")
                                    justification = raw_result.get("justification", "")
                                    sources = raw_result.get("resolved_sources", [])
                                    
                                    st.markdown(f"**Answer:** {answer_text}")
                                    st.markdown(f"*Reasoning:* {justification}")
                                    if sources:
                                        st.caption(f"Sources: {', '.join(sources)}")
                                    
                                    st.session_state.messages.append({
                                        "role": "assistant", 
                                        "content": f"**Answer:** {answer_text}\n\n*Reasoning:* {justification}",
                                        "sources": sources
                                    })
        else:
            st.subheader("2. Chat with Document")
            st.info("Please complete the Lease Summary Extraction first to enable Chat.")
