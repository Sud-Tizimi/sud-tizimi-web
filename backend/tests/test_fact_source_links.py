"""Links from facts to legal sources, drawn in the UI as the reasoning chain."""
from __future__ import annotations

import unittest

from app.api.schemas.ai_analysis import AICaseDocumentInput
from app.services.ai_law.case_synthesis import synthesize_case_locally
from app.services.ai_law.rag import link_sources_to_facts, retrieve_case_sources


class FactSourceLinkTests(unittest.TestCase):
    def test_each_source_is_linked_only_to_facts_that_share_its_terms(self) -> None:
        synthesis = synthesize_case_locally(
            [
                AICaseDocumentInput(
                    document_id="claim",
                    filename="document-1.pdf",
                    text=(
                        "Javobgar qarz shartnomasi bo'yicha pul oldi. "
                        "Kamera videoyozuvi sudga taqdim etildi. "
                        "Suddan qarzni undirishni so'rayman."
                    ),
                )
            ]
        )
        sources = link_sources_to_facts(retrieve_case_sources(synthesis), synthesis)
        self.assertTrue(sources)
        statements = {fact.fact_id: fact.statement for fact in synthesis.facts}
        linked = {statements[fact_id] for source in sources for fact_id in source.fact_ids}
        self.assertIn("Javobgar qarz shartnomasi bo'yicha pul oldi.", linked)
        self.assertNotIn("Kamera videoyozuvi sudga taqdim etildi.", linked)


if __name__ == "__main__":
    unittest.main()
