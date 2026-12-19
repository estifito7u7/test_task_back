from rest_framework.pagination import PageNumberPagination


class MyTasksPagination(PageNumberPagination):
    page_size = 8
