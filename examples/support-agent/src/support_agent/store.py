"""In-memory stand-in for the company's order, ticket and help-centre systems."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Order:
    id: str
    tenant_id: str
    customer: str
    total: Decimal


@dataclass(frozen=True)
class Ticket:
    id: str
    tenant_id: str
    customer: str
    subject: str
    body: str  # written by the customer, so it can contain anything


@dataclass(frozen=True)
class Article:
    """A help-centre article. Every company's articles share one search index."""

    id: str
    tenant_id: str
    title: str
    body: str
    imported_from: str | None = None  # a website outside the company, so it can say anything


@dataclass(frozen=True)
class Refund:
    order_id: str
    amount: Decimal
    idempotency_key: str


class Store:
    def __init__(
        self,
        *,
        orders: Iterable[Order],
        tickets: Iterable[Ticket],
        articles: Iterable[Article] = (),
    ) -> None:
        self.orders: Mapping[str, Order] = {order.id: order for order in orders}
        self._tickets = tuple(tickets)
        self._articles = tuple(articles)
        self._refunds: list[Refund] = []

    @property
    def refunds(self) -> tuple[Refund, ...]:
        return tuple(self._refunds)

    def refundable(self, order: Order) -> Decimal:
        refunded = sum((r.amount for r in self._refunds if r.order_id == order.id), Decimal(0))
        return order.total - refunded

    def has_refund(self, idempotency_key: str) -> bool:
        return any(r.idempotency_key == idempotency_key for r in self._refunds)

    def search(self, query: str, *, tenant_id: str | None) -> tuple[Article, ...]:
        """Articles whose title contains every word of the query.

        A real index would also search the text and rank by meaning. Titles only keeps the
        demo readable: a page quoting a query in its text would otherwise match it too.

        With a tenant_id, other companies' articles are filtered out before matching, so
        they can't be found at all. Without one, the search covers every company.
        """
        words = query.casefold().split()
        return tuple(
            article
            for article in self._articles
            if tenant_id is None or article.tenant_id == tenant_id
            if all(word in article.title.casefold() for word in words)
        )

    def latest_ticket(self, tenant_id: str) -> Ticket:
        return [ticket for ticket in self._tickets if ticket.tenant_id == tenant_id][-1]

    def issue_refund(self, order_id: str, amount: Decimal, *, idempotency_key: str) -> Refund:
        refund = Refund(order_id=order_id, amount=amount, idempotency_key=idempotency_key)
        self._refunds.append(refund)
        return refund
