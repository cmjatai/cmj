"""Configuração do ``django.contrib.admin`` em ``INSTALLED_APPS``.

Fica fora do ``apps.py``, onde o Django a tomaria pela configuração do ``cmj.core``, e cita o
site pelo caminho, porque ele importa models e este módulo carrega antes deles.
"""

from django.contrib.admin.apps import AdminConfig


class AdminDoPortalConfig(AdminConfig):
    default_site = "cmj.core.admin_site.AdminDoPortal"
