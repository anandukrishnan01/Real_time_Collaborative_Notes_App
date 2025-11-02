from django.core.cache import cache
from rest_framework.pagination import PageNumberPagination


class VersionHistoryPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 50

    def get_paginated_response(self, data, cache_key=None):
        response_data = {
            'count': self.page.paginator.count,
            'next': self.get_next_link(),
            'previous': self.get_previous_link(),
            'current_page': self.page.number,
            'total_pages': self.page.paginator.num_pages,
            'page_size': self.get_page_size(self.request),
            'results': data
        }

        # Cache the response if cache_key is provided
        if cache_key and self.page.number <= 5:  # Cache only first 5 pages
            cache.set(cache_key, response_data, timeout=300)  # 5 minutes

        return response_data
