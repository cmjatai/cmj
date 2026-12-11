from cmj.loa.models.m_loa import Loa


class LoaContextDataMixin:

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        path = context.get("path", "")
        context["path"] = f"{path} container container-loa"

        try:

            if self.model == Loa:
                # LOA-CRUD-073
                if (
                    hasattr(self, "object")
                    and self.object
                    and Loa.service.tem_emenda_em_elaboracao(self.object)
                ):
                    context["subnav_template_name"] = (
                        "loa/subnav_loa_em_tramitacao.yaml"
                    )
            elif self.crud.parent_field == "loa":
                obj = self.loa if hasattr(self, "loa") and self.loa else self.object

                # Ensure obj is a Loa instance
                if obj and hasattr(obj, "loa"):
                    obj = obj.loa
                if not obj:
                    obj = Loa.objects.get(pk=self.kwargs.get("pk"))

                if obj and Loa.service.tem_emenda_em_elaboracao(obj):
                    context["subnav_template_name"] = (
                        "loa/subnav_loa_em_tramitacao.yaml"
                    )
                    # context['title'] = f"LOA {obj.ano}"
        except Exception as e:
            # Optionally log the exception or handle it as needed
            pass

        return context
