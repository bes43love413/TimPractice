from django.apps import AppConfig
from django.db.backends.signals import connection_created


class CatalogConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'catalog'

    def ready(self):
        from .catalog_search import configure_catalog_collation

        connection_created.connect(configure_catalog_collation,
                                   dispatch_uid="timpractice.catalog.collation")
