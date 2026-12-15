from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views
from . import reports, views

urlpatterns = [
    path('admin/', admin.site.urls),

    path('login/', auth_views.LoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),

    path('api/v1/', include('authentication.urls')),

    path('', views.home, name='home'),
    path('agent/insights/', views.agent_insights, name='agent_insights'),
    path('reports/movements/', reports.MovementReportView.as_view(), name='report_movements'),
    path('reports/movements/csv/', reports.MovementReportCSVView.as_view(), name='report_movements_csv'),
    path('reports/idle-products/', reports.IdleProductReportView.as_view(), name='report_idle_products'),
    path('reports/idle-products/csv/', reports.IdleProductReportCSVView.as_view(), name='report_idle_products_csv'),
    path('reports/abc/', reports.ABCReportView.as_view(), name='report_abc'),
    path('reports/abc/csv/', reports.ABCReportCSVView.as_view(), name='report_abc_csv'),
    path('', include('brands.urls')),
    path('', include('categories.urls')),
    path('', include('suppliers.urls')),
    path('', include('inflows.urls')),
    path('', include('outflows.urls')),
    path('', include('products.urls')),

]
