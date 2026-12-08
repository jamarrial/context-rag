from uuid import UUID, uuid4

import pytest

from app.domain.errors import NotFoundError
from app.domain.experience import ExperienceCreate
from app.domain.limits import SearchLimits
from app.domain.principal import FIXED_PRINCIPAL, Principal
from app.domain.search import SearchRequest
from app.llm.catalog import load_catalog
from app.retrieval.chunking import count_tokens
from app.services import experiences, items
from app.services import runtime as service_runtime
from app.services.ingest import run_ingest
from app.services.search import search_experience
from tests.fakes import FakeProfiler, second_organization
from tests.fixtures import samples

pytestmark = pytest.mark.anyio

LEASE = samples.MARKDOWN.encode()
BILL = samples.TEXT.encode()


async def experience_with(
    *files: tuple[str, bytes], principal: Principal = FIXED_PRINCIPAL
) -> UUID:
    created = await experiences.create_experience(
        principal, ExperienceCreate(experienceType="loan_application")
    )
    for filename, data in files:
        operation, _ = await items.upload_item(
            principal, created.id, filename=filename, data=data
        )
        await run_ingest(operation.id)
    return created.id


async def test_a_search_returns_the_chunk_that_answers_best_first(
    db: None, fakes: None
) -> None:
    experience_id = await experience_with(("lease.md", LEASE), ("bill.txt", BILL))

    result = await search_experience(
        FIXED_PRINCIPAL,
        experience_id,
        SearchRequest(query="What is the monthly rent in dollars?", maxResults=2),
    )

    best = result.results[0]
    assert len(result.results) == 2
    assert "1,450 dollars" in best.text
    assert best.item_title == "lease.md"
    assert best.locator.headings == ["Lease Agreement", "Rent"]
    assert best.vector_rank is not None
    assert best.keyword_rank is not None
    assert best.fused_score > 0
    assert result.results[0].rerank_score >= result.results[1].rerank_score


async def test_the_keyword_list_finds_an_exact_amount(db: None, fakes: None) -> None:
    experience_id = await experience_with(("lease.md", LEASE), ("bill.txt", BILL))

    result = await search_experience(
        FIXED_PRINCIPAL, experience_id, SearchRequest(query="86.40", maxResults=5)
    )

    bill = next(hit for hit in result.results if "86.40" in hit.text)
    assert bill.keyword_rank == 1
    assert bill is result.results[0]


async def test_a_search_never_leaves_its_experience_or_its_organization(
    db: None, fakes: None
) -> None:
    searched = await experience_with(("lease.md", LEASE))
    sibling = await experience_with(("lease.md", LEASE), ("bill.txt", BILL))
    other = await second_organization()
    theirs = await experience_with(("lease.md", LEASE), principal=other)

    result = await search_experience(
        FIXED_PRINCIPAL,
        searched,
        SearchRequest(query="monthly rent dollars", maxResults=20),
    )
    in_sibling = await search_experience(
        FIXED_PRINCIPAL,
        sibling,
        SearchRequest(query="monthly rent dollars", maxResults=20),
    )

    searched_items = {
        item.id
        for item in (
            await items.list_items(
                FIXED_PRINCIPAL, searched, page_size=10, page_token=None
            )
        ).results
    }
    assert len(result.results) == 3
    assert {hit.item_id for hit in result.results} == searched_items
    assert {hit.item_id for hit in in_sibling.results}.isdisjoint(searched_items)
    with pytest.raises(NotFoundError):
        await search_experience(
            FIXED_PRINCIPAL, theirs, SearchRequest(query="monthly rent dollars")
        )
    with pytest.raises(NotFoundError):
        await search_experience(other, searched, SearchRequest(query="monthly rent"))


async def test_top_k_and_the_candidate_depth_bound_what_comes_back(
    db: None, fakes: None
) -> None:
    experience_id = await experience_with(("lease.md", LEASE), ("bill.txt", BILL))
    query = SearchRequest(query="rent lease tenant bill amount", maxResults=1)

    one = await search_experience(FIXED_PRINCIPAL, experience_id, query)
    shallow = await search_experience(
        FIXED_PRINCIPAL,
        experience_id,
        SearchRequest(query=query.query, maxResults=20),
        limits=SearchLimits(candidate_depth=1),
    )

    assert len(one.results) == 1
    assert 1 <= len(shallow.results) <= 2


async def test_an_empty_experience_gives_no_hits(db: None, fakes: None) -> None:
    experience_id = await experience_with()

    result = await search_experience(
        FIXED_PRINCIPAL, experience_id, SearchRequest(query="anything")
    )

    assert result.results == []


async def test_a_deleted_or_unknown_experience_cannot_be_searched(
    db: None, fakes: None
) -> None:
    deleted = await experience_with(("lease.md", LEASE))
    await experiences.delete_experience(FIXED_PRINCIPAL, deleted)

    for experience_id in (deleted, uuid4()):
        with pytest.raises(NotFoundError):
            await search_experience(
                FIXED_PRINCIPAL, experience_id, SearchRequest(query="rent")
            )


def test_max_results_left_out_and_null_mean_the_same() -> None:
    left_out = SearchRequest(query="rent")
    null = SearchRequest.model_validate({"query": "rent", "maxResults": None})

    assert left_out.max_results is None
    assert null == left_out


@pytest.mark.parametrize("max_results", [0, 21])
def test_max_results_stays_within_its_limits(max_results: int) -> None:
    with pytest.raises(ValueError, match="maxResults"):
        SearchRequest(query="rent", maxResults=max_results)


async def test_the_real_parser_embedder_and_reranker_work_on_all_four_samples(
    db: None, profiler: FakeProfiler
) -> None:
    retrieval = load_catalog().retrieval
    real = service_runtime.get_runtime()
    service_runtime.set_runtime(
        service_runtime.Runtime(
            embedder=real.embedder,
            reranker=real.reranker,
            tokenizer_model=real.tokenizer_model,
            max_chunk_tokens=real.max_chunk_tokens,
            profile_call=profiler,
        )
    )
    try:
        experience_id = await experience_with(
            ("pay-stub.pdf", samples.pdf_bytes()),
            ("letter.docx", samples.docx_bytes()),
            ("lease.md", LEASE),
            ("bill.txt", BILL),
        )
        listed = await items.list_items(
            FIXED_PRINCIPAL, experience_id, page_size=10, page_token=None
        )
        everything = await search_experience(
            FIXED_PRINCIPAL,
            experience_id,
            SearchRequest(query="dollars", maxResults=20),
        )
        rent = await search_experience(
            FIXED_PRINCIPAL,
            experience_id,
            SearchRequest(query="How much is the monthly rent?", maxResults=3),
        )
        salary = await search_experience(
            FIXED_PRINCIPAL,
            experience_id,
            SearchRequest(query="annual salary of the applicant", maxResults=3),
        )
        net_pay = await search_experience(
            FIXED_PRINCIPAL,
            experience_id,
            SearchRequest(query="net pay for the period", maxResults=3),
        )
    finally:
        service_runtime.set_runtime(None)

    assert real.embedder.model_name == retrieval.embedder
    assert {item.state for item in listed.results} == {"READY"}
    assert len(listed.results) == 4
    assert len(profiler.texts) == 4
    assert all(
        count_tokens(
            hit.text,
            tokenizer_model=retrieval.embedder,
            max_tokens=retrieval.max_chunk_tokens,
        )
        <= retrieval.max_chunk_tokens
        for hit in everything.results
    )
    assert (rent.results[0].item_title, "1,450 dollars" in rent.results[0].text) == (
        "lease.md",
        True,
    )
    assert salary.results[0].item_title == "letter.docx"
    assert net_pay.results[0].item_title == "pay-stub.pdf"
    assert net_pay.results[0].locator.pages == [1]
    assert net_pay.results[0].locator.items[0].box is not None
