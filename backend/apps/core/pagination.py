from rest_framework.pagination import PageNumberPagination


class FlexiblePagination(PageNumberPagination):
    """?page=2&page_size=100. The demo screens ask for everything at once (page_size up to 10,000)."""

    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 10_000
