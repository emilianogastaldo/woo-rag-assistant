"""Agente: registrazione condizionale dei tool e loop di tool calling.

Copre gli scenari obbligatori 1 e 2 di CLAUDE.md: l'anonimo ha il RAG ma non i
tool ordini, e una richiesta sugli ordini degrada in un invito ad accedere.
"""
from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from app.agent import answer, build_toolset, system_prompt
from app.auth.session import Session
from app.rag.chain import RetrievalResult, Source
from app.tools.orders import OrderService
from tests.conftest import FakeWooClient, make_order

SESSION = Session(email="mario.rossi@example.com", customer_id=12)

ANON_TOOLS = {"cerca_informazioni_negozio", "verifica_disponibilita_prodotto", "elenco_prodotti",
              "cerca_prodotti"}
ORDER_TOOLS = {"stato_ordine", "elenco_ordini"}


class FakeKnowledgeBase:
    def __init__(self, result: RetrievalResult) -> None:
        self.result = result
        self.queries: list[str] = []

    async def search(self, query: str, k: int | None = None) -> RetrievalResult:
        self.queries.append(query)
        return self.result


class FakeCatalog:
    async def list_products(self) -> str:
        return "Prodotto: T-shirt Bio (SKU TSHIRT-BIO)"

    async def check_availability(self, product: str, limit: int = 3) -> str:
        return f"Prodotto: {product}\nDisponibilità: disponibile"


class FakeOrderService:
    def __init__(self) -> None:
        self.asked: list[int] = []

    async def get_order(self, order_number: int) -> str:
        self.asked.append(order_number)
        return "Ordine #22\nStato: completato (consegnato)"

    async def list_orders(self, limit: int = 5, **filters) -> str:
        return "Ordine #22"


class FakeLLM:
    """Sostituisce il modello: restituisce risposte predefinite in sequenza."""

    def __init__(self, *responses: AIMessage) -> None:
        self.responses = list(responses)
        self.seen: list[list] = []

    async def ainvoke(self, messages):
        self.seen.append(list(messages))
        return self.responses.pop(0)


def anon_toolset(**kwargs):
    return build_toolset(
        None,
        knowledge_base=kwargs.pop("knowledge_base", FakeKnowledgeBase(RetrievalResult(""))),
        catalog=FakeCatalog(),
        **kwargs,
    )


def auth_toolset(**kwargs):
    return build_toolset(
        SESSION,
        knowledge_base=kwargs.pop("knowledge_base", FakeKnowledgeBase(RetrievalResult(""))),
        catalog=FakeCatalog(),
        order_service=kwargs.pop("order_service", FakeOrderService()),
        **kwargs,
    )


def tool_names(toolset) -> set[str]:
    return {tool.name for tool in toolset.tools}


def test_utente_anonimo_non_ha_i_tool_ordini():
    toolset = anon_toolset()
    assert tool_names(toolset) == ANON_TOOLS
    assert not ORDER_TOOLS & tool_names(toolset)


def test_utente_autenticato_ha_anche_i_tool_ordini():
    assert ANON_TOOLS | ORDER_TOOLS == tool_names(auth_toolset())


def test_la_firma_del_tool_ordini_non_espone_il_customer_id():
    """Il modello può chiedere solo il numero d'ordine: il cliente lo mette il codice."""
    toolset = auth_toolset()
    schema = next(t for t in toolset.tools if t.name == "stato_ordine").args_schema
    assert set(schema.model_fields) == {"numero_ordine"}


def test_il_prompt_non_contiene_il_customer_id():
    other_customer = Session(email=SESSION.email, customer_id=34)
    prompt = system_prompt(SESSION)
    assert prompt == system_prompt(other_customer)
    assert SESSION.email not in prompt


def test_il_prompt_anonimo_invita_ad_accedere():
    assert "accedere" in system_prompt(None).lower()


async def test_risposta_rag_raccoglie_le_fonti_dai_metadati():
    kb = FakeKnowledgeBase(
        RetrievalResult(
            context="La spedizione standard costa 4,90 €.",
            chunks={
                "chunk-test": Source(title="Spedizioni", url="http://x/spedizioni", type="page"),
            },
        )
    )
    toolset = anon_toolset(knowledge_base=kb)
    llm = FakeLLM(
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "cerca_informazioni_negozio",
                    "args": {"domanda": "costo spedizione"},
                    "id": "call-1",
                }
            ],
        ),
        AIMessage(content="La spedizione standard costa 4,90 €. [chunk-test]"),
    )
    result = await answer("quanto costa la spedizione?", session=None, toolset=toolset, llm=llm)
    assert "4,90" in result.reply
    assert result.sources == [{
        "title": "Spedizioni", "url": "http://x/spedizioni", "type": "page",
        "chunk_ids": ["chunk-test"],
    }]
    assert result.tools_used == ["cerca_informazioni_negozio"]
    assert kb.queries == ["costo spedizione"]


async def test_tool_ordini_invocato_dal_modello_quando_autenticato():
    orders = FakeOrderService()
    toolset = auth_toolset(order_service=orders)
    llm = FakeLLM(
        AIMessage(
            content="",
            tool_calls=[{"name": "stato_ordine", "args": {"numero_ordine": 22}, "id": "c1"}],
        ),
        AIMessage(content="Il tuo ordine #22 è stato consegnato."),
    )
    result = await answer("a che punto è l'ordine 22?", session=SESSION, toolset=toolset, llm=llm)
    assert orders.asked == [22]
    assert "22" in result.reply
    assert result.tools_used == ["stato_ordine"]


@pytest.mark.parametrize(
    ("question", "delivery_metadata", "deadline", "model_requests_policy"),
    [
        (
            "Posso ancora restituire l'ordine 22?",
            [{"key": "_wrag_delivery_date", "value": "2026-06-22T14:30:00Z"}],
            ": 22/07/2026",
            False,
        ),
        (
            "Posso rendere l'ordine 22? Usa il completamento come consegna.",
            [],
            ": non calcolabile",
            False,
        ),
        ("Posso fare il reso per l'ordine 22?", [], ": non calcolabile", True),
    ],
)
async def test_reso_combina_dati_ordine_e_policy(
    question, delivery_metadata, deadline, model_requests_policy
):
    woo = FakeWooClient({"orders": [make_order(
        22, SESSION.customer_id, status="completed", date_completed="2026-06-20T10:15:00",
        meta_data=delivery_metadata,
    )]})
    kb = FakeKnowledgeBase(RetrievalResult(
        context="[chunk-policy] Puoi fare un reso entro 30 giorni dalla consegna.",
        chunks={"chunk-policy": Source(title="Resi", url="https://shop.test/resi", type="page")},
    ))
    calls = [{"name": "stato_ordine", "args": {"numero_ordine": 22}, "id": "order-call"}]
    if model_requests_policy:
        calls.append({
            "name": "cerca_informazioni_negozio",
            "args": {"domanda": "Condizioni di reso"},
            "id": "policy-call",
        })
    llm = FakeLLM(
        AIMessage(content="", tool_calls=calls), AIMessage(content="Verifica [chunk-policy]"),
    )
    toolset = auth_toolset(
        knowledge_base=kb, order_service=OrderService(SESSION.customer_id, client=woo),
    )
    result = await answer(question, session=SESSION, toolset=toolset, llm=llm)

    assert result.tools_used == ["stato_ordine", "cerca_informazioni_negozio"]
    assert result.sources[0]["chunk_ids"] == ["chunk-policy"]
    assert len(kb.queries) == 1
    assert "22" not in kb.queries[0]
    assistant_message, order_message, policy_message = llm.seen[1][-3:]
    assert [call["id"] for call in assistant_message.tool_calls] == [
        order_message.tool_call_id, policy_message.tool_call_id,
    ]
    assert "Data completamento: 20/06/2026" in order_message.content
    assert deadline in order_message.content
    assert "30 giorni dalla consegna" in policy_message.content


async def test_chiamata_a_tool_non_registrato_non_viene_eseguita():
    """Se il modello inventa una chiamata a un tool assente, il loop non la esegue."""
    toolset = anon_toolset()
    llm = FakeLLM(
        AIMessage(
            content="",
            tool_calls=[{"name": "stato_ordine", "args": {"numero_ordine": 22}, "id": "c1"}],
        ),
        AIMessage(content="Per vedere i tuoi ordini devi accedere al tuo account."),
    )
    result = await answer("a che punto è l'ordine 22?", session=None, toolset=toolset, llm=llm)
    assert result.tools_used == []
    assert "accedere" in result.reply.lower()


async def test_catalog_overview_uses_live_data_without_document_citations():
    kb = FakeKnowledgeBase(RetrievalResult(""))
    llm = FakeLLM(
        AIMessage(content="", tool_calls=[{"name": "elenco_prodotti", "args": {}, "id": "cat"}]),
        AIMessage(content="Vendiamo la T-shirt Bio."),
    )
    result = await answer("che prodotti ci sono?", session=None,
                          toolset=anon_toolset(knowledge_base=kb), llm=llm)
    assert result.reply == "Vendiamo la T-shirt Bio."
    assert result.tools_used == ["elenco_prodotti"]
    assert result.sources == []
    assert kb.queries == []
