from cmj.utils import register_all_models_in_admin

# cada draft é só do dono (API-ACS-037): nem a equipe os vê aqui
register_all_models_in_admin(__name__, exceto=("Draft", "DraftMidia"))
