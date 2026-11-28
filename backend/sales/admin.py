from django.contrib import admin
from .models import Shop, Product, Sale, SaleItem

admin.site.register(Shop)
admin.site.register(Product)
admin.site.register(Sale)
admin.site.register(SaleItem)
