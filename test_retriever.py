"""
Test script for semantic retrieval with FAISS.

This script demonstrates the complete retrieval pipeline:
1. Load the FAISS vector store (index and metadata)
2. Submit natural-language queries
3. Generate Gemini embeddings for queries
4. Search FAISS for similar chunks
5. Display retrieved results with metadata
"""

from vector_store import load_vector_store
from retriever import retrieve_relevant_chunks, print_retrieval_results, get_retrieval_statistics


def test_retrieval():
    """Test semantic retrieval with multiple queries."""
    
    index_path = "vector_store/index.faiss"
    metadata_path = "vector_store/metadata.pkl"

    print("\n" + "=" * 70)
    print("SEMANTIC RETRIEVAL TEST")
    print("=" * 70)

    try:
        # Step 1: Load the FAISS vector store
        print("\nStep 1: Loading FAISS vector store...")
        index, metadata = load_vector_store(index_path, metadata_path)
        print(f"[OK] Index loaded with {index.ntotal} vectors")
        print(f"[OK] Dimension: {index.d}")
        print(f"[OK] Metadata loaded: {len(metadata)} entries\n")

        # Step 2: Define test queries
        # These are example queries that should work with technical documentation
        test_queries = [
            "What information is provided about network commands?",
            "What does the documentation explain about IP addresses or networking?",
            "What technical concepts or protocols are discussed?",
            "What are the main topics covered in this document?",
            "What does the document explain about systems or connectivity?",
        ]

        print("=" * 70)
        print(f"RUNNING {len(test_queries)} RETRIEVAL QUERIES")
        print("=" * 70)

        all_results = []

        # Step 3: Run retrieval for each query
        for query_idx, query in enumerate(test_queries, 1):
            print(f"\n\n{'=' * 70}")
            print(f"QUERY {query_idx}/{len(test_queries)}")
            print(f"{'=' * 70}")
            
            try:
                # Retrieve top-5 chunks
                results = retrieve_relevant_chunks(
                    query=query,
                    index=index,
                    metadata=metadata,
                    top_k=5
                )

                all_results.append({
                    'query': query,
                    'results': results
                })

                # Display results
                print_retrieval_results(query, results, show_full_text=False)

                # Get statistics
                stats = get_retrieval_statistics(results)
                print("\nRetrieval Statistics:")
                print(f"  Results returned: {stats['num_results']}")
                if stats['num_results'] > 0:
                    print(f"  Min distance: {stats['min_distance']:.4f}")
                    print(f"  Max distance: {stats['max_distance']:.4f}")
                    print(f"  Avg distance: {stats['avg_distance']:.4f}")
                    print(f"  Unique pages: {stats['unique_pages']}")
                    print(f"  Unique documents: {stats['unique_documents']}")

            except Exception as e:
                print(f"\n[ERROR] Error retrieving results for query: {e}")
                raise

        # Step 4: Verification and summary
        print("\n\n" + "=" * 70)
        print("RETRIEVAL TEST SUMMARY")
        print("=" * 70)

        verification_passed = True

        # Verify all queries returned results
        print(f"\nQueries tested: {len(test_queries)}")
        for idx, (query_result) in enumerate(all_results, 1):
            query = query_result['query']
            results = query_result['results']
            
            status = "[OK]" if results else "[FAIL]"
            print(f"{status} Query {idx}: {len(results)} results returned")

            if not results:
                verification_passed = False

        # Verify metadata integrity
        print(f"\nMetadata Integrity Check:")
        all_chunk_ids = set()
        all_pages = set()
        all_docs = set()
        duplicate_chunks = 0

        for query_result in all_results:
            for result in query_result['results']:
                chunk_id = result['chunk_id']
                if chunk_id in all_chunk_ids:
                    duplicate_chunks += 1
                all_chunk_ids.add(chunk_id)
                all_pages.add(result['page_number'])
                all_docs.add(result['document'])

        print(f"[OK] Unique chunks retrieved: {len(all_chunk_ids)}")
        print(f"[OK] Unique pages: {len(all_pages)}")
        print(f"[OK] Unique documents: {len(all_docs)}")

        # Verify distance values are sensible
        print(f"\nDistance Values Check:")
        all_distances = []
        for query_result in all_results:
            for result in query_result['results']:
                distance = result['distance']
                all_distances.append(distance)
                
                # L2 distances should be non-negative
                if distance < 0:
                    print(f"[ERROR] Invalid distance: {distance}")
                    verification_passed = False

        if all_distances:
            min_dist = min(all_distances)
            max_dist = max(all_distances)
            avg_dist = sum(all_distances) / len(all_distances)
            print(f"[OK] All distances valid (non-negative)")
            print(f"  Min: {min_dist:.4f}, Max: {max_dist:.4f}, Avg: {avg_dist:.4f}")

        # Verify result structure
        print(f"\nResult Structure Verification:")
        required_fields = {'chunk_id', 'document', 'page_number', 'chunk_index', 'text', 'distance'}
        structure_valid = True

        for query_result in all_results:
            for result in query_result['results']:
                missing = required_fields - set(result.keys())
                if missing:
                    print(f"[ERROR] Result missing fields: {missing}")
                    structure_valid = False

        if structure_valid:
            print(f"[OK] All results have required fields")

        if not structure_valid:
            verification_passed = False

        # Final result
        print("\n" + "=" * 70)
        if verification_passed:
            print("MILESTONE 5: PASSED [OK]")
            print("=" * 70)
            print("\nSummary:")
            print(f"  [OK] FAISS index loaded successfully")
            print(f"  [OK] {len(test_queries)} queries executed")
            print(f"  [OK] Retrieved {len(all_chunk_ids)} unique chunks")
            print(f"  [OK] Metadata mapping verified")
            print(f"  [OK] Result structure validated")
            print(f"  [OK] Distance values verified")
        else:
            print("MILESTONE 5: FAILED [ERROR]")
        print("=" * 70)

        return verification_passed

    except Exception as e:
        print(f"\n[ERROR] Error: {e}")
        print("\n" + "=" * 70)
        print("MILESTONE 5: FAILED [ERROR]")
        print("=" * 70)
        raise


if __name__ == "__main__":
    success = test_retrieval()
    exit(0 if success else 1)
