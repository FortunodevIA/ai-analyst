from pydantic import BaseModel, Field, ConfigDict

class KPI(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nom: str = ""
    valeur: str = ""
    statut: str = Field(default="NON_VERIFIABLE", description="JUSTE, CORRIGE ou NON_VERIFIABLE")

class Graphique(BaseModel):
    model_config = ConfigDict(extra="ignore")
    titre: str = "Graphique"
    type: str = "bar"
    axe_x: str = ""
    axe_y: str = ""

class PlanDashboard(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kpis: list[KPI] = Field(default_factory=list)
    graphiques: list[Graphique] = Field(default_factory=list)
    couleur_principale: str = "#1A2E4A"
    disposition: str = ""
    rapport: str = ""
    recommandations: list[str] = Field(default_factory=list)