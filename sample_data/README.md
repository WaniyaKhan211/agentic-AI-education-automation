# Sample Data & Document Preparation

This folder holds sample lecture notes (PDF or `.txt` files) used to test document ingestion, chunking, vector storage in Supabase, summarization, and quiz generation.

## How Documents Are Prepared
1. Place `.pdf`, `.txt` or `.md` study notes in this directory (or upload them through the web interface).
2. Text is extracted cleanly and split into overlapping chunks for embedding generation.
3. Metadata (filename, topic, upload timestamp) is preserved alongside each chunk in Supabase (`pgvector`).
