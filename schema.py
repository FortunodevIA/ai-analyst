from pydantic import BaseModel, Field

class KPI(BaseModel):
    nom: str
    valeur: str
    statut: str = Field
class Graphique(BaseModel):
    titre: str
    type: str
    axe_x: str
    axe_y: str

class PlanDashboard(BaseModel):
    kpis: list[KPI]
    graphiques: list[Graphique]
    couleur_principale: str
    disposition: str
    rapport: str
    recommandations: list[str]