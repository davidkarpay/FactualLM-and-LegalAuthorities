#!/usr/bin/env python3
"""
Create FAISS indices for Florida and U.S. Constitutions.

Processes parsed constitutional provisions into embedding-ready documents
and generates FAISS indices for semantic search integration.
"""

import json
import sys
from pathlib import Path
from typing import List, Dict, Any, Tuple
from dataclasses import dataclass
from datetime import datetime, timezone

# Check if we have FAISS
HAS_FAISS = False
try:
    import faiss
    import numpy as np
    from sentence_transformers import SentenceTransformer
    HAS_FAISS = True
    print("✓ FAISS and sentence-transformers available")
except ImportError:
    print("⚠ FAISS or sentence-transformers not available - will prepare embedding-ready documents only")


@dataclass
class EmbeddingDocument:
    """Document prepared for embedding."""
    doc_id: str
    text: str
    metadata: Dict[str, Any]


class ConstitutionIndexBuilder:
    """Builds FAISS indices for constitutional documents."""
    
    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.parsed_dir = base_dir / "data" / "constitutions" / "parsed"
        self.faiss_dir = base_dir / "data" / "faiss_legal"
        self.faiss_dir.mkdir(exist_ok=True, parents=True)
        
        # E5-small-v2 model for consistency with existing indices
        self.model_name = "intfloat/e5-small-v2"
        self.embedding_dim = 384
        
        if HAS_FAISS:
            self.model = SentenceTransformer(self.model_name)
            print(f"Loaded model: {self.model_name}")
    
    def prepare_florida_constitution(self) -> List[EmbeddingDocument]:
        """Prepare Florida Constitution for embedding."""
        print("\n1. Preparing Florida Constitution...")
        
        fl_file = self.parsed_dir / "florida_constitution_parsed.json"
        if not fl_file.exists():
            print(f"Error: {fl_file} not found")
            return []
        
        with open(fl_file, 'r', encoding='utf-8') as f:
            provisions = json.load(f)
        
        documents = []
        for provision in provisions:
            # Create embedding text with context
            if provision['provision_type'] == 'preamble':
                embedding_text = f"Florida Constitution Preamble\n\n{provision['full_text']}"
                doc_id = "fl_const_preamble"
            elif provision['provision_type'] == 'article':
                embedding_text = (f"Florida Constitution Article {provision['article_num']}: "
                                f"{provision['article_title']}\n\n{provision['full_text']}")
                doc_id = f"fl_const_art_{provision['article_num']}"
            else:  # section
                embedding_text = (f"Florida Constitution Article {provision['article_num']}, "
                                f"Section {provision['section_num']}: {provision.get('section_title', '')}\n\n"
                                f"{provision['full_text']}")
                doc_id = f"fl_const_art_{provision['article_num']}_sec_{provision['section_num']}"
            
            # Add query augmentation for better retrieval
            embedding_text = f"query: legal florida constitution {embedding_text}"
            
            documents.append(EmbeddingDocument(
                doc_id=doc_id,
                text=embedding_text,
                metadata={
                    "doc_type": "florida_constitution",
                    "citation": provision['citation'],
                    "article": provision.get('article_num'),
                    "section": provision.get('section_num'),
                    "title": provision.get('article_title') or provision.get('section_title', ''),
                    "provision_type": provision['provision_type'],
                    "cross_references": provision.get('cross_references', [])
                }
            ))
        
        print(f"   Prepared {len(documents)} Florida Constitution documents")
        return documents
    
    def prepare_us_constitution(self) -> List[EmbeddingDocument]:
        """Prepare U.S. Constitution for embedding."""
        print("\n2. Preparing U.S. Constitution...")
        
        us_file = self.parsed_dir / "us_constitution_parsed.json"
        if not us_file.exists():
            print(f"Error: {us_file} not found")
            return []
        
        with open(us_file, 'r', encoding='utf-8') as f:
            provisions = json.load(f)
        
        documents = []
        for provision in provisions:
            # Create embedding text with context
            if provision['provision_type'] == 'preamble':
                embedding_text = f"United States Constitution Preamble\n\n{provision['full_text']}"
                doc_id = "us_const_preamble"
            elif provision['provision_type'] == 'article':
                embedding_text = (f"U.S. Constitution Article {provision['article_num']}: "
                                f"{provision['article_title']}\n\n{provision['full_text']}")
                doc_id = f"us_const_art_{provision['article_num']}"
            elif provision['provision_type'] == 'section':
                embedding_text = (f"U.S. Constitution Article {provision['article_num']}, "
                                f"Section {provision['section_num']}\n\n{provision['full_text']}")
                doc_id = f"us_const_art_{provision['article_num']}_sec_{provision['section_num']}"
            else:  # amendment
                title = provision.get('section_title', '')
                embedding_text = (f"U.S. Constitution Amendment {provision['amendment_num']}"
                                f"{': ' + title if title else ''}\n\n{provision['full_text']}")
                doc_id = f"us_const_amend_{provision['amendment_num']}"
            
            # Add query augmentation
            embedding_text = f"query: legal united states constitution {embedding_text}"
            
            documents.append(EmbeddingDocument(
                doc_id=doc_id,
                text=embedding_text,
                metadata={
                    "doc_type": "us_constitution",
                    "citation": provision['citation'],
                    "article": provision.get('article_num'),
                    "section": provision.get('section_num'),
                    "amendment": provision.get('amendment_num'),
                    "title": provision.get('article_title') or provision.get('section_title', ''),
                    "provision_type": provision['provision_type'],
                    "ratification_date": provision.get('ratification_date'),
                    "cross_references": provision.get('cross_references', [])
                }
            ))
        
        print(f"   Prepared {len(documents)} U.S. Constitution documents")
        return documents
    
    def save_embedding_ready_documents(self, documents: List[EmbeddingDocument], 
                                      constitution_type: str) -> Path:
        """Save documents in embedding-ready format."""
        output_dir = self.faiss_dir / f"{constitution_type}_constitution"
        output_dir.mkdir(exist_ok=True, parents=True)
        
        # Save documents
        docs_file = output_dir / "documents.jsonl"
        with open(docs_file, 'w', encoding='utf-8') as f:
            for doc in documents:
                f.write(json.dumps({
                    "doc_id": doc.doc_id,
                    "content": doc.metadata.get('title', ''),
                    "metadata": doc.metadata
                }, ensure_ascii=False) + '\n')
        
        # Save embedding texts
        texts_file = output_dir / "embedding_texts.jsonl"
        with open(texts_file, 'w', encoding='utf-8') as f:
            for doc in documents:
                f.write(json.dumps({
                    "doc_id": doc.doc_id,
                    "text": doc.text
                }, ensure_ascii=False) + '\n')
        
        # Save IDs
        ids_file = output_dir / "ids.jsonl"
        with open(ids_file, 'w', encoding='utf-8') as f:
            for doc in documents:
                f.write(json.dumps({"id": doc.doc_id}, ensure_ascii=False) + '\n')
        
        # Save metadata
        meta_file = output_dir / "meta.json"
        meta_data = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "model": self.model_name,
            "embedding_dim": self.embedding_dim,
            "document_count": len(documents),
            "constitution_type": constitution_type,
            "status": "embedding_ready" if not HAS_FAISS else "processing",
            "doc_type": f"{constitution_type}_constitution"
        }
        
        with open(meta_file, 'w', encoding='utf-8') as f:
            json.dump(meta_data, f, indent=2, ensure_ascii=False)
        
        print(f"   Saved embedding-ready documents to {output_dir}")
        return output_dir
    
    def generate_faiss_index(self, documents: List[EmbeddingDocument], output_dir: Path) -> bool:
        """Generate FAISS index from documents."""
        if not HAS_FAISS:
            print("   ⚠ FAISS not available - skipping index generation")
            return False
        
        print(f"   Generating FAISS index for {len(documents)} documents...")
        
        # Generate embeddings
        texts = [doc.text for doc in documents]
        embeddings = self.model.encode(
            texts,
            batch_size=32,
            show_progress_bar=True,
            convert_to_numpy=True,
            normalize_embeddings=True  # Important for IndexFlatIP
        )
        
        print(f"   Generated embeddings: {embeddings.shape}")
        
        # Create FAISS index (using Inner Product for normalized vectors)
        index = faiss.IndexFlatIP(self.embedding_dim)
        index.add(embeddings.astype('float32'))
        
        # Save index
        index_file = output_dir / "index.faiss"
        faiss.write_index(index, str(index_file))
        
        # Update metadata
        meta_file = output_dir / "meta.json"
        with open(meta_file, 'r') as f:
            meta_data = json.load(f)
        
        meta_data['status'] = 'indexed'
        meta_data['vector_count'] = len(embeddings)
        meta_data['indexed_at'] = datetime.now(timezone.utc).isoformat()
        
        with open(meta_file, 'w') as f:
            json.dump(meta_data, f, indent=2, ensure_ascii=False)
        
        print(f"   ✓ FAISS index created with {len(embeddings)} vectors")
        return True
    
    def update_unified_metadata(self):
        """Update the unified metadata file with constitution indices."""
        unified_meta_file = self.faiss_dir / "unified_meta.json"
        
        if unified_meta_file.exists():
            with open(unified_meta_file, 'r') as f:
                unified_meta = json.load(f)
        else:
            unified_meta = {
                "created_at": datetime.now(timezone.utc).isoformat(),
                "version": "1.0",
                "embedding_model": self.model_name,
                "document_types": {}
            }
        
        # Add Florida Constitution
        fl_dir = self.faiss_dir / "florida_constitution"
        if (fl_dir / "meta.json").exists():
            with open(fl_dir / "meta.json", 'r') as f:
                fl_meta = json.load(f)
            unified_meta["document_types"]["florida_constitution"] = {
                "count": fl_meta["document_count"],
                "output_dir": str(fl_dir.relative_to(self.base_dir)),
                "index_ready": fl_meta["status"] == "indexed"
            }
        
        # Add U.S. Constitution
        us_dir = self.faiss_dir / "us_constitution"
        if (us_dir / "meta.json").exists():
            with open(us_dir / "meta.json", 'r') as f:
                us_meta = json.load(f)
            unified_meta["document_types"]["us_constitution"] = {
                "count": us_meta["document_count"],
                "output_dir": str(us_dir.relative_to(self.base_dir)),
                "index_ready": us_meta["status"] == "indexed"
            }
        
        # Calculate totals
        unified_meta["total_documents"] = sum(
            doc_info["count"] for doc_info in unified_meta["document_types"].values()
        )
        
        unified_meta["indices_created"] = [
            doc_type for doc_type, info in unified_meta["document_types"].items()
            if info.get("index_ready", False)
        ]
        
        with open(unified_meta_file, 'w') as f:
            json.dump(unified_meta, f, indent=2, ensure_ascii=False)
        
        print(f"\n✓ Updated unified metadata: {unified_meta_file}")


def main():
    """Main function to create constitution indices."""
    base_dir = Path("/Users/davidluciankarpay/Projects/Legal Authorities")
    
    print("=" * 60)
    print("CONSTITUTIONAL FAISS INDEX BUILDER")
    print("=" * 60)
    
    builder = ConstitutionIndexBuilder(base_dir)
    
    # Process Florida Constitution
    fl_documents = builder.prepare_florida_constitution()
    if fl_documents:
        fl_dir = builder.save_embedding_ready_documents(fl_documents, "florida")
        if HAS_FAISS:
            builder.generate_faiss_index(fl_documents, fl_dir)
    
    # Process U.S. Constitution
    us_documents = builder.prepare_us_constitution()
    if us_documents:
        us_dir = builder.save_embedding_ready_documents(us_documents, "us")
        if HAS_FAISS:
            builder.generate_faiss_index(us_documents, us_dir)
    
    # Update unified metadata
    builder.update_unified_metadata()
    
    print("\n" + "=" * 60)
    print("CONSTITUTION INDICES COMPLETE")
    print("=" * 60)
    
    if HAS_FAISS:
        print("✓ Both constitutions fully indexed and ready for search")
    else:
        print("✓ Embedding-ready documents created")
        print("  Run this script again after installing:")
        print("  pip install faiss-cpu sentence-transformers")
    
    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)