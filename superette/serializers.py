# fichier: superette/serializers.py
# Fichier À CRÉER (n'existe pas encore dans superette/) — n'existe pas par défaut

from decimal import Decimal
from rest_framework import serializers
from .models import (
    Role, Utilisateur, Categorie, Produit, Client, Fournisseur, Depense,
)


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["libelle"]


class UtilisateurSerializer(serializers.ModelSerializer):
    # Lecture seule : l'identifiant de connexion vit sur compte.username
    # (le User Django), pas sur Utilisateur — exposé ici pour que l'admin
    # puisse le voir avant de le modifier (UtilisateurEditionSerializer).
    username = serializers.CharField(source="compte.username", read_only=True)

    class Meta:
        model = Utilisateur
        # Liste EXPLICITE des champs exposés — jamais fields = "__all__"
        # sur un modèle contenant un mot de passe : mot_de_passe_hash
        # ne doit JAMAIS apparaître dans une réponse JSON.
        fields = [
            "id", "nom", "telephone", "username", "role", "actif", "date_creation",
            "permissions_supplementaires", "est_compte_principal", "employe_id", "salaire_mensuel",
        ]
        read_only_fields = ["date_creation"]

    # Fiche de paie liée (voir Employe.utilisateur) : null si la personne
    # n'est pas (encore) dans la paie.
    employe_id = serializers.SerializerMethodField()
    salaire_mensuel = serializers.SerializerMethodField()

    def _employe(self, obj):
        try:
            return obj.employe
        except Exception:
            return None

    def get_employe_id(self, obj):
        e = self._employe(obj)
        return e.id if e else None

    def get_salaire_mensuel(self, obj):
        e = self._employe(obj)
        return e.salaire_mensuel if e else None


class CategorieSerializer(serializers.ModelSerializer):
    parent_libelle = serializers.CharField(source="parent.libelle", read_only=True, default=None)
    chemin = serializers.CharField(read_only=True)

    class Meta:
        model = Categorie
        fields = ["id", "libelle", "parent", "parent_libelle", "chemin"]

    def validate_parent(self, parent):
        if parent is None:
            return parent
        if parent.parent_id is not None:
            raise serializers.ValidationError("Une sous-catégorie ne peut pas avoir elle-même de sous-catégorie.")
        if self.instance is not None:
            if parent.pk == self.instance.pk:
                raise serializers.ValidationError("Une catégorie ne peut pas être son propre parent.")
            if self.instance.sous_categories.exists():
                raise serializers.ValidationError("Cette catégorie a des sous-catégories : elle reste un rayon principal.")
        return parent


class ProduitSerializer(serializers.ModelSerializer):
    # SerializerMethodField : un champ calculé, pas stocké en base.
    # Utilise la méthode stock_bas() qu'on a écrite dans le modèle.
    stock_bas = serializers.SerializerMethodField()
    # StringRelatedField : au lieu de renvoyer categorie: 3 (juste l'id),
    # renvoie categorie: "Boissons" (le __str__ du modèle lié) —
    # plus lisible côté Flutter sans requête supplémentaire.
    categorie_nom = serializers.StringRelatedField(source="categorie", read_only=True)
    # Rayon de premier niveau (filtres de la caisse) et chemin complet.
    categorie_principale = serializers.CharField(source="categorie.principale.libelle", read_only=True)
    categorie_chemin = serializers.CharField(source="categorie.chemin", read_only=True)
    # Prix d'achat du stock initial, à la création seulement (produit scanné
    # puis ajouté au catalogue avec le stock déjà en rayon) : sans lui, ce
    # stock coûterait 0 F et la marge des premières ventes serait fausse.
    # Ensuite, seules les réceptions font évoluer le prix de revient (CUMP).
    prix_achat_initial = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0"),
        write_only=True, required=False, allow_null=True,
    )

    class Meta:
        model = Produit
        fields = [
            "id", "nom", "marque", "code_barre", "prix_achat_moyen", "prix_vente",
            "prix_vente_gros", "seuil_gros", "unites_par_carton",
            "unite_vente", "quantite_stock", "seuil_alerte", "categorie", "categorie_nom",
            "categorie_principale", "categorie_chemin",
            "actif", "stock_bas", "date_peremption", "prix_achat_initial",
        ]
        # prix_achat_moyen n'est JAMAIS modifiable directement depuis l'API :
        # il est recalculé automatiquement par la logique métier des
        # réceptions (chapitre suivant), jamais saisi à la main.
        read_only_fields = ["prix_achat_moyen"]

    def get_stock_bas(self, obj):
        return obj.stock_bas()

    def create(self, validated_data):
        prix_achat = validated_data.pop("prix_achat_initial", None)
        if prix_achat is not None:
            validated_data["prix_achat_moyen"] = prix_achat
        return super().create(validated_data)

    def update(self, instance, validated_data):
        # Jamais en modification : le prix de revient d'un produit qui a déjà
        # du stock et des ventes ne se corrige que par une réception.
        validated_data.pop("prix_achat_initial", None)
        return super().update(instance, validated_data)

    def validate_prix_vente(self, value):
        # Validation personnalisée : un prix de vente à 0 est suspect
        # (probablement une erreur de saisie), on le bloque ici plutôt
        # que de laisser une CHECK constraint SQL renvoyer une erreur
        # 500 illisible à l'utilisateur.
        if value <= 0:
            raise serializers.ValidationError("Le prix de vente doit être strictement positif.")
        return value

    def validate(self, data):
        # prix_vente_gros et seuil_gros vont toujours ensemble : soit le
        # produit n'a pas de palier de gros, soit il a les deux valeurs.
        prix_gros = data.get("prix_vente_gros", getattr(self.instance, "prix_vente_gros", None))
        seuil_gros = data.get("seuil_gros", getattr(self.instance, "seuil_gros", None))
        if (prix_gros is None) != (seuil_gros is None):
            raise serializers.ValidationError(
                "Le prix de gros et le seuil de quantité doivent être renseignés ensemble."
            )
        return data


class ClientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Client
        fields = ["id", "nom", "telephone", "adresse", "solde_credit", "points_fidelite"]
        # solde_credit ne doit pas être modifiable en écriture directe
        # via l'API générale — il changera uniquement via la logique
        # métier des ventes à crédit / remboursements
        read_only_fields = ["solde_credit"]


class DepenseSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)

    class Meta:
        model = Depense
        fields = [
            "id", "montant", "categorie", "description", "date_depense",
            "type_recurrence", "utilisateur", "utilisateur_nom",
        ]
        # utilisateur en lecture seule : il est fixé automatiquement
        # dans la vue à partir du token, jamais choisi par le client
        # (empêcherait un caissier de créer une dépense au nom de l'admin)
        read_only_fields = ["utilisateur"]


class FournisseurSerializer(serializers.ModelSerializer):
    class Meta:
        model = Fournisseur
        fields = ["id", "nom", "contact", "solde_du"]
        # Même règle que Client.solde_credit : jamais modifiable en
        # écriture directe, uniquement via les réceptions et paiements.
        read_only_fields = ["solde_du"]


# ============================================================
# Chapitre 12 — Ventes : logique métier avec verrouillage et
# transaction atomique. À partir d'ici, les serializers ne se
# contentent plus de mapper des champs : ils portent de la logique.
# ============================================================

from django.db import transaction
from django.db.models import F, Sum
from .models import Livreur, Livraison, PaiementLivreur, StatutLivraison
from .models import TransactionCaisse, VenteProduits, LigneVente, SessionCaisse, StatutSession, PaiementVente
from .permissions import peut_accorder_remises


class LigneVenteEcritureSerializer(serializers.Serializer):
    # serializers.Serializer (pas ModelSerializer) : on ne veut PAS
    # créer directement un objet LigneVente ici, juste valider la
    # forme des données reçues. La création réelle se fait "à la main"
    # dans VenteCreationSerializer.create(), où on a besoin de vérifier
    # le stock avant de créer quoi que ce soit.
    produit = serializers.PrimaryKeyRelatedField(queryset=Produit.objects.filter(actif=True))
    quantite = serializers.DecimalField(max_digits=10, decimal_places=3, min_value=Decimal("0.001"))
    prix_unitaire_vente = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0"), required=False
    )


class LigneVenteLectureSerializer(serializers.ModelSerializer):
    produit_nom = serializers.StringRelatedField(source="produit", read_only=True)
    # Propagé jusqu'au reçu/à l'historique : sans ça, le frontend ne
    # peut pas savoir s'il doit afficher "2" ou "0.750 kg".
    produit_unite_vente = serializers.CharField(source="produit.unite_vente", read_only=True)
    quantite_retournee = serializers.SerializerMethodField()
    quantite_restante = serializers.SerializerMethodField()

    class Meta:
        model = LigneVente
        fields = [
            "id", "produit", "produit_nom", "produit_unite_vente", "quantite", "prix_unitaire_vente",
            "quantite_retournee", "quantite_restante",
        ]

    def get_quantite_retournee(self, obj):
        # .all() + somme Python : profite du prefetch_related de la vue
        # (une requête par liste au lieu d'une par ligne de vente).
        return sum((r.quantite for r in obj.retours.all()), Decimal("0"))

    def get_quantite_restante(self, obj):
        return obj.quantite - self.get_quantite_retournee(obj)


class PaiementVenteEcritureSerializer(serializers.Serializer):
    # Jamais "mixte" au niveau d'une ligne — seulement les modes simples.
    mode_paiement = serializers.ChoiceField(choices=["especes", "wave", "orange_money", "credit"])
    montant = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))


def _prix_ligne(ligne, produit):
    """Prix envoyé s'il y en a un (déjà contrôlé par validate()), sinon le
    prix catalogue — y compris le prix de gros au-delà du seuil."""
    prix = ligne.get("prix_unitaire_vente")
    return prix if prix is not None else produit.prix_pour(ligne["quantite"])


class LivraisonEcritureSerializer(serializers.Serializer):
    """Option « livraison » d'une vente (POST /api/ventes/, clé "livraison")."""
    adresse = serializers.CharField(max_length=255)
    contact_nom = serializers.CharField(max_length=100, required=False, allow_blank=True)
    contact_telephone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    instructions = serializers.CharField(max_length=255, required=False, allow_blank=True)
    frais = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"), required=False)
    frais_a_charge = serializers.ChoiceField(choices=["client", "boutique"], required=False)
    livreur = serializers.PrimaryKeyRelatedField(queryset=Livreur.objects.filter(actif=True), required=False, allow_null=True)
    remuneration_livreur = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"), required=False)


def frais_factures(livraison_data):
    """Frais ajoutés au ticket : seulement s'ils sont à la charge du client."""
    if not livraison_data or livraison_data.get("frais_a_charge", "client") != "client":
        return Decimal("0")
    return livraison_data.get("frais") or Decimal("0")


def remuneration_par_defaut(livreur, frais):
    """Livreur externe : le prix de sa course (ou les frais de la livraison) ;
    livreur de la boutique : rien, il est déjà payé au mois."""
    if livreur is None or livreur.type_livreur != "externe":
        return Decimal("0")
    return livreur.remuneration_par_course if livreur.remuneration_par_course > 0 else (frais or Decimal("0"))


def ajouter_historique(livraison, action, utilisateur, detail=""):
    from django.utils import timezone as tz
    livraison.historique = [*(livraison.historique or []), {
        "date": tz.now().isoformat(),
        "statut": livraison.statut,
        "action": action,
        "utilisateur": getattr(utilisateur, "nom", str(utilisateur)),
        "detail": detail,
    }]


class VenteCreationSerializer(serializers.Serializer):
    """
    Serializer d'ÉCRITURE pour créer une vente complète en un seul
    appel API : POST /api/ventes/
    {
      "client": 3,                          // optionnel
      "mode_paiement": "wave",
      "lignes": [
        {"produit": 1, "quantite": 2},
        {"produit": 5, "quantite": 1, "prix_unitaire_vente": "500.00"}
      ]
    }

    Paiement mixte (le total est réparti sur plusieurs lignes) :
    {
      "mode_paiement": "mixte",
      "client": 7,
      "paiements": [
        {"mode_paiement": "especes", "montant": "5000.00"},
        {"mode_paiement": "credit", "montant": "3000.00"}
      ],
      "lignes": [...]
    }
    """
    client = serializers.PrimaryKeyRelatedField(
        queryset=Client.objects.all(), required=False, allow_null=True
    )
    mode_paiement = serializers.ChoiceField(choices=["especes", "wave", "orange_money", "credit", "mixte", "livraison"])
    lignes = LigneVenteEcritureSerializer(many=True)
    # Vente à livrer (adresse, frais, livreur...) — voir LivraisonEcritureSerializer.
    livraison = LivraisonEcritureSerializer(required=False, allow_null=True)
    # Réduction sur le total de la vente (montant, pas pourcentage — le
    # frontend calcule déjà un éventuel pourcentage en montant avant
    # l'envoi, pour que le serveur n'ait qu'une seule règle à valider).
    reduction_montant = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0"), required=False
    )
    paiements = PaiementVenteEcritureSerializer(many=True, required=False)

    def validate_lignes(self, value):
        if not value:
            raise serializers.ValidationError("Une vente doit contenir au moins une ligne.")
        return value

    def validate(self, data):
        # Une vente à crédit (simple ou la part crédit d'un paiement
        # mixte) doit pouvoir être réclamée à quelqu'un — impossible de
        # la laisser anonyme, contrairement aux autres modes où
        # l'anonymat est un choix légitime.
        if data.get("mode_paiement") == "credit" and not data.get("client"):
            raise serializers.ValidationError(
                "Une vente à crédit doit être attribuée à un client identifié (pas anonyme)."
            )

        if data.get("mode_paiement") == "livraison" and not data.get("livraison"):
            raise serializers.ValidationError(
                "Le paiement à la livraison n'est possible que pour une vente livrée (renseigne la livraison)."
            )

        paiements = data.get("paiements")
        if data.get("mode_paiement") == "mixte":
            if not paiements or len(paiements) < 2:
                raise serializers.ValidationError(
                    "Un paiement mixte doit contenir au moins deux lignes — utilise directement "
                    "le mode correspondant pour un paiement simple."
                )
            lignes_credit = [p for p in paiements if p["mode_paiement"] == "credit"]
            if len(lignes_credit) > 1:
                raise serializers.ValidationError("Un paiement mixte ne peut avoir qu'une seule part à crédit.")
            if lignes_credit and not data.get("client"):
                raise serializers.ValidationError(
                    "La part à crédit d'un paiement mixte doit être attribuée à un client identifié."
                )
        elif paiements:
            raise serializers.ValidationError(
                "\"paiements\" ne s'utilise qu'avec mode_paiement=\"mixte\"."
            )

        reduction = data.get("reduction_montant") or Decimal("0")

        # Le prix est une donnée du catalogue, pas du client HTTP : sans la
        # permission "remises", le prix envoyé doit être exactement le prix
        # catalogue (détail/gros) et aucune réduction n'est acceptée.
        # Autrement, un caissier pourrait vendre à 1 F sans laisser de trace.
        autorise = peut_accorder_remises(self.context.get("utilisateur"))
        if not autorise:
            if reduction > 0:
                raise serializers.ValidationError(
                    "Tu n'as pas l'autorisation d'accorder une réduction — demande à un admin."
                )
            for ligne in data.get("lignes", []):
                prix_saisi = ligne.get("prix_unitaire_vente")
                prix_catalogue = ligne["produit"].prix_pour(ligne["quantite"])
                if prix_saisi is not None and prix_saisi != prix_catalogue:
                    raise serializers.ValidationError(
                        f"Tu n'as pas l'autorisation de modifier le prix de {ligne['produit'].nom} "
                        f"(prix catalogue : {prix_catalogue} F)."
                    )

        sous_total = sum(
            _prix_ligne(ligne, ligne["produit"]) * ligne["quantite"]
            for ligne in data.get("lignes", [])
        )
        if reduction > 0 and reduction > sous_total:
            raise serializers.ValidationError("La réduction dépasse le sous-total de la vente.")

        if paiements:
            total_paiements = sum(p["montant"] for p in paiements)
            total_attendu = sous_total - reduction + frais_factures(data.get("livraison"))
            if abs(total_paiements - total_attendu) > Decimal("0.01"):
                raise serializers.ValidationError(
                    f"La somme des paiements ({total_paiements} F) ne correspond pas "
                    f"au total de la vente ({total_attendu} F)."
                )
        return data

    def create(self, validated_data):
        lignes_data = validated_data.pop("lignes")
        utilisateur = self.context["utilisateur"]  # injecté depuis la vue

        # transaction.atomic() : tout le bloc réussit ensemble, ou
        # tout est annulé (rollback) au moindre problème — y compris
        # si une exception Python est levée n'importe où dans le bloc.
        with transaction.atomic():
            # Toute vente doit être rattachée à une session de caisse
            # ouverte — c'est ce qui permet de produire un rapport Z
            # fiable à la fermeture (voir SessionCaisse). Vérifié ici,
            # au tout début du bloc atomic, avant tout verrou produit.
            session = SessionCaisse.objects.filter(
                utilisateur=utilisateur, statut=StatutSession.OUVERTE
            ).first()
            if session is None:
                raise serializers.ValidationError(
                    "Aucune session de caisse ouverte — ouvre la caisse avant d'enregistrer une vente."
                )

            montant_total = 0
            lignes_pretes = []

            for ligne in lignes_data:
                # select_for_update() : verrouille la ligne PRODUIT en
                # base jusqu'à la fin de la transaction. Une deuxième
                # vente simultanée sur le même produit devra ATTENDRE
                # que cette transaction se termine avant de lire le
                # stock à son tour — élimine la course critique.
                produit = Produit.objects.select_for_update().get(pk=ligne["produit"].pk)

                if produit.quantite_stock < ligne["quantite"]:
                    # Lever une exception ICI annule tout le bloc atomic :
                    # aucune ligne déjà traitée avant celle-ci ne sera
                    # sauvegardée. C'est exactement le comportement voulu.
                    raise serializers.ValidationError(
                        f"Stock insuffisant pour {produit} "
                        f"(disponible: {produit.quantite_stock}, demandé: {ligne['quantite']})"
                    )

                prix = _prix_ligne(ligne, produit)
                montant_total += prix * ligne["quantite"]
                lignes_pretes.append((produit, ligne["quantite"], prix))

            # La réduction est soustraite AVANT de créer la transaction :
            # montant_total doit toujours refléter ce qui est réellement
            # encaissé, puisque les points fidélité et l'incrément du
            # solde crédit (plus bas) se basent dessus.
            reduction = validated_data.get("reduction_montant") or Decimal("0")
            livraison_data = validated_data.get("livraison")
            montant_total = (montant_total - reduction + frais_factures(livraison_data)).quantize(Decimal("0.01"))

            transaction_caisse = TransactionCaisse.objects.create(
                montant_total=montant_total,
                mode_paiement=validated_data["mode_paiement"],
                utilisateur=utilisateur,
                client=validated_data.get("client"),
                session_caisse=session,
            )
            vente = VenteProduits.objects.create(
                transaction=transaction_caisse, reduction_montant=reduction
            )

            # Paiement mixte : une ligne PaiementVente par mode déclaré.
            # validate() a déjà vérifié que leur somme == montant_total.
            paiements_data = validated_data.get("paiements") or []
            montant_credit = Decimal("0")
            for paiement in paiements_data:
                PaiementVente.objects.create(
                    vente=transaction_caisse,
                    mode_paiement=paiement["mode_paiement"],
                    montant=paiement["montant"],
                )
                if paiement["mode_paiement"] == "credit":
                    montant_credit = paiement["montant"]

            for produit, quantite, prix in lignes_pretes:
                LigneVente.objects.create(
                    vente=vente, produit=produit, quantite=quantite, prix_unitaire_vente=prix
                )
                # F("quantite_stock") - quantite : décrémentation faite
                # DIRECTEMENT en SQL (UPDATE ... SET stock = stock - 2),
                # pas en Python (produit.quantite_stock -= 2 puis save()).
                # Différence cruciale : la version Python lit une valeur,
                # la modifie en mémoire, puis l'écrit — deux requêtes
                # concurrentes pourraient se marcher dessus même AVEC le
                # verrou. F() fait tout en une seule opération atomique
                # côté base de données.
                produit.quantite_stock = F("quantite_stock") - quantite
                produit.save(update_fields=["quantite_stock"])

            client = validated_data.get("client")
            if client is not None:
                # Règle de fidélité : 1 point par tranche de 500 F
                # dépensés. C'est la même formule que l'app affichait
                # déjà en estimation avant l'encaissement — maintenant
                # elle est réellement appliquée, pas juste montrée.
                points_gagnes = int(montant_total // 500)
                if points_gagnes > 0:
                    client.points_fidelite = F("points_fidelite") + points_gagnes
                    client.save(update_fields=["points_fidelite"])

                # Vente à crédit : rien n'est encaissé maintenant, le
                # montant s'ajoute à la dette du client au lieu d'un
                # paiement réel — remboursable plus tard (voir
                # RemboursementCreditSerializer plus bas). En paiement
                # mixte, seule LA PART à crédit (pas le total) s'ajoute.
                if validated_data["mode_paiement"] == "credit":
                    client.solde_credit = F("solde_credit") + montant_total
                    client.save(update_fields=["solde_credit"])
                elif validated_data["mode_paiement"] == "mixte" and montant_credit > 0:
                    client.solde_credit = F("solde_credit") + montant_credit
                    client.save(update_fields=["solde_credit"])

            if livraison_data:
                livreur = livraison_data.get("livreur")
                frais = livraison_data.get("frais") or Decimal("0")
                remuneration = livraison_data.get("remuneration_livreur")
                livraison = Livraison(
                    vente=transaction_caisse,
                    livreur=livreur,
                    adresse=livraison_data["adresse"],
                    contact_nom=livraison_data.get("contact_nom") or (client.nom if client else ""),
                    contact_telephone=livraison_data.get("contact_telephone") or ((client.telephone or "") if client else ""),
                    instructions=livraison_data.get("instructions", ""),
                    frais=frais,
                    frais_a_charge=livraison_data.get("frais_a_charge", "client"),
                    remuneration_livreur=remuneration if remuneration is not None else remuneration_par_defaut(livreur, frais),
                    paiement_a_la_livraison=validated_data["mode_paiement"] == "livraison",
                    montant_a_encaisser=montant_total if validated_data["mode_paiement"] == "livraison" else Decimal("0"),
                    utilisateur=utilisateur,
                )
                ajouter_historique(livraison, "Livraison créée", utilisateur,
                                   f"Livreur : {livreur.nom}" if livreur else "Livreur à choisir")
                livraison.save()

            return transaction_caisse


class PaiementVenteLectureSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaiementVente
        fields = ["id", "mode_paiement", "montant"]


class TransactionCaisseLectureSerializer(serializers.ModelSerializer):
    lignes = LigneVenteLectureSerializer(source="venteproduits.lignes", many=True, read_only=True)
    caissier_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)
    client_nom = serializers.StringRelatedField(source="client", read_only=True)
    # SerializerMethodField plutôt qu'un simple source="client.telephone" :
    # évite une AttributeError quand la vente est anonyme (client=None).
    client_telephone = serializers.SerializerMethodField()
    client_adresse = serializers.SerializerMethodField()
    reduction_montant = serializers.SerializerMethodField()
    sous_total = serializers.SerializerMethodField()
    montant_retourne = serializers.SerializerMethodField()
    montant_net = serializers.SerializerMethodField()
    # Liste vide pour toute vente non-mixte — champ additif.
    paiements = PaiementVenteLectureSerializer(many=True, read_only=True)
    livraison = serializers.SerializerMethodField()

    class Meta:
        model = TransactionCaisse
        fields = [
            "id", "numero", "date_heure", "montant_total", "mode_paiement",
            "caissier_nom", "client_nom", "client_telephone", "client_adresse", "annulee", "lignes",
            "reduction_montant", "sous_total", "montant_retourne", "montant_net", "paiements",
            "date_annulation", "montant_annulation_especes", "livraison",
        ]

    def get_livraison(self, obj):
        livraison = getattr(obj, "livraison", None)
        if livraison is None:
            return None
        return {
            "id": livraison.id, "numero": livraison.numero, "statut": livraison.statut, "adresse": livraison.adresse,
            "contact_nom": livraison.contact_nom, "contact_telephone": livraison.contact_telephone,
            "frais": livraison.frais, "frais_a_charge": livraison.frais_a_charge,
            "livreur_nom": livraison.livreur.nom if livraison.livreur else None,
            "paiement_a_la_livraison": livraison.paiement_a_la_livraison,
            "montant_a_encaisser": livraison.montant_a_encaisser, "encaisse": livraison.encaisse,
        }

    def get_client_telephone(self, obj):
        return obj.client.telephone if obj.client else None

    def get_client_adresse(self, obj):
        return obj.client.adresse if obj.client else None

    def get_reduction_montant(self, obj):
        vente = getattr(obj, "venteproduits", None)
        montant = vente.reduction_montant if vente else Decimal("0")
        return montant.quantize(Decimal("0.01"))

    def get_montant_retourne(self, obj):
        total = sum((r.montant_total for r in obj.retours.all()), Decimal("0"))
        return Decimal(total).quantize(Decimal("0.01"))

    def get_montant_net(self, obj):
        return (obj.montant_total - self.get_montant_retourne(obj)).quantize(Decimal("0.01"))

    def get_sous_total(self, obj):
        # obj.montant_total peut porter plus de 2 décimales en mémoire
        # (Decimal(2dp) * Decimal(3dp) = 5dp, jamais réarrondi tant que
        # l'objet n'est pas relu depuis la base) — quantize() ici évite
        # de propager ce bruit de précision dans un champ affiché tel quel.
        total = obj.montant_total + self.get_reduction_montant(obj)
        # Sous-total = articles seuls : les frais de livraison payés par le
        # client sont dans montant_total mais pas dans les articles.
        livraison = getattr(obj, "livraison", None)
        if livraison is not None and livraison.frais_a_charge == "client":
            total -= livraison.frais
        return total.quantize(Decimal("0.01"))


# ============================================================
# Retour produit / remboursement partiel — retourne tout ou partie
# d'une ligne de vente déjà enregistrée. Ne modifie jamais
# TransactionCaisse.montant_total ; montant_net se calcule à la lecture.
# ============================================================

from .models import RetourVente, LigneRetour


class LigneRetourEcritureSerializer(serializers.Serializer):
    ligne_vente = serializers.PrimaryKeyRelatedField(queryset=LigneVente.objects.all())
    quantite = serializers.DecimalField(max_digits=10, decimal_places=3, min_value=Decimal("0.001"))


class RetourVenteCreationSerializer(serializers.Serializer):
    """
    POST /api/ventes/<id>/retour/
    {
      "lignes": [{"ligne_vente": 45, "quantite": 1}],
      "rembourser_en_especes": false,
      "commentaire": "Produit périmé"
    }
    Le contexte doit fournir "vente" (la TransactionCaisse déjà verrouillée
    par la vue) et "utilisateur".
    """
    lignes = LigneRetourEcritureSerializer(many=True)
    rembourser_en_especes = serializers.BooleanField(required=False, default=False)
    commentaire = serializers.CharField(required=False, allow_blank=True, max_length=255)

    def validate_lignes(self, value):
        if not value:
            raise serializers.ValidationError("Un retour doit contenir au moins une ligne.")
        return value

    def validate(self, data):
        vente = self.context["vente"]
        if vente.annulee:
            raise serializers.ValidationError("Cette vente est annulée, aucun retour n'est possible.")
        venteproduits = getattr(vente, "venteproduits", None)
        if venteproduits is None:
            raise serializers.ValidationError("Les retours ne s'appliquent qu'aux ventes de produits.")

        for ligne in data["lignes"]:
            if ligne["ligne_vente"].vente_id != venteproduits.pk:
                raise serializers.ValidationError("Une des lignes indiquées n'appartient pas à cette vente.")
        ids = [ligne["ligne_vente"].pk for ligne in data["lignes"]]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Une même ligne de vente apparaît deux fois dans ce retour.")

        if data.get("rembourser_en_especes"):
            if vente.mode_paiement != "mixte":
                raise serializers.ValidationError(
                    "\"Rembourser en espèces\" ne s'applique qu'à une vente en paiement mixte."
                )
            if not vente.paiements.filter(mode_paiement="especes").exists():
                raise serializers.ValidationError(
                    "Cette vente n'a pas de portion payée en espèces à rembourser en liquide."
                )

        utilisateur = self.context["utilisateur"]
        if not SessionCaisse.objects.filter(utilisateur=utilisateur, statut=StatutSession.OUVERTE).exists():
            raise serializers.ValidationError(
                "Aucune session de caisse ouverte — ouvre la caisse avant d'enregistrer un retour."
            )
        return data

    def create(self, validated_data):
        vente = self.context["vente"]
        utilisateur = self.context["utilisateur"]

        with transaction.atomic():
            session = SessionCaisse.objects.filter(utilisateur=utilisateur, statut=StatutSession.OUVERTE).first()
            if session is None:
                raise serializers.ValidationError(
                    "Aucune session de caisse ouverte — ouvre la caisse avant d'enregistrer un retour."
                )

            montant_total = Decimal("0")
            lignes_pretes = []
            for ligne in validated_data["lignes"]:
                # select_for_update() verrouille la ligne de vente le
                # temps du calcul de la quantité déjà retournue, pour
                # empêcher deux retours concurrents de dépasser la
                # quantité vendue à eux deux.
                ligne_vente = LigneVente.objects.select_for_update().get(pk=ligne["ligne_vente"].pk)
                deja_retournee = ligne_vente.retours.aggregate(total=Sum("quantite"))["total"] or Decimal("0")
                restante = ligne_vente.quantite - deja_retournee
                if ligne["quantite"] > restante:
                    raise serializers.ValidationError(
                        f"Impossible de retourner {ligne['quantite']} de {ligne_vente.produit.nom} "
                        f"— il n'en reste que {restante} à retourner sur cette ligne."
                    )
                montant_ligne = ligne_vente.prix_unitaire_vente * ligne["quantite"]
                montant_total += montant_ligne
                lignes_pretes.append((ligne_vente, ligne["quantite"], restante))

            # La réduction accordée sur la vente s'applique aussi au retour,
            # au prorata : on ne rend jamais plus que ce qui a été payé.
            # Ex. vente 2000 F remisée à 1000 F -> rendre tout = 1000 F.
            reduction = vente.venteproduits.reduction_montant
            sous_total = vente.montant_total + reduction
            if reduction > 0 and sous_total > 0:
                montant_total = montant_total * vente.montant_total / sous_total
            montant_total = montant_total.quantize(Decimal("0.01"))

            deja_rembourse = vente.retours.aggregate(total=Sum("montant_total"))["total"] or Decimal("0")
            reste_a_rembourser = vente.montant_total - deja_rembourse
            rendu_maintenant = {lv.pk: quantite for lv, quantite, _ in lignes_pretes}
            tout_est_rendu = all(
                l.quantite
                - (l.retours.aggregate(total=Sum("quantite"))["total"] or Decimal("0"))
                - rendu_maintenant.get(l.pk, Decimal("0"))
                <= 0
                for l in vente.venteproduits.lignes.all()
            )
            # Dernier retour qui solde la vente : on rend exactement le reste
            # (absorbe les écarts d'arrondi des retours précédents).
            if tout_est_rendu or montant_total > reste_a_rembourser:
                montant_total = reste_a_rembourser
            if montant_total <= 0:
                raise serializers.ValidationError("Cette vente a déjà été entièrement remboursée.")

            if vente.mode_paiement == "especes":
                affecte_caisse = True
            elif vente.mode_paiement == "mixte":
                affecte_caisse = bool(validated_data.get("rembourser_en_especes"))
            else:
                affecte_caisse = False

            retour = RetourVente.objects.create(
                vente=vente,
                session_caisse=session,
                utilisateur=utilisateur,
                montant_total=montant_total,
                affecte_caisse=affecte_caisse,
                commentaire=validated_data.get("commentaire", ""),
            )
            for ligne_vente, quantite, _ in lignes_pretes:
                LigneRetour.objects.create(retour=retour, ligne_vente=ligne_vente, quantite=quantite)
                produit = Produit.objects.select_for_update().get(pk=ligne_vente.produit_id)
                produit.quantite_stock = F("quantite_stock") + quantite
                produit.save(update_fields=["quantite_stock"])

            # Une vente à crédit remboursée en partie réduit d'autant la
            # dette du client — peut devenir négatif si le client avait
            # déjà remboursé une partie de cette même vente (avoir en
            # faveur du client, assumé et affiché comme tel côté fiche client).
            if vente.mode_paiement == "credit" and vente.client_id:
                client = Client.objects.select_for_update().get(pk=vente.client_id)
                client.solde_credit = F("solde_credit") - montant_total
                client.save(update_fields=["solde_credit"])
            elif vente.mode_paiement == "mixte" and vente.client_id:
                # La part à crédit d'une vente mixte n'est pas rattachée à
                # des lignes précises (juste un montant global) — on
                # réduit donc la dette au prorata de la part que ce retour
                # représente sur le total de la vente d'origine.
                ligne_credit = vente.paiements.filter(mode_paiement="credit").first()
                if ligne_credit:
                    montant_a_deduire = (ligne_credit.montant * montant_total / vente.montant_total).quantize(
                        Decimal("0.01")
                    )
                    client = Client.objects.select_for_update().get(pk=vente.client_id)
                    client.solde_credit = F("solde_credit") - montant_a_deduire
                    client.save(update_fields=["solde_credit"])

            return retour


class RetourVenteLectureSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)

    class Meta:
        model = RetourVente
        fields = [
            "id", "numero", "vente", "session_caisse", "utilisateur_nom", "date_heure",
            "montant_total", "affecte_caisse", "commentaire",
        ]


# ============================================================
# Chapitre 13 — Approvisionnement : réception de marchandise
# avec recalcul automatique du CUMP (coût unitaire moyen pondéré)
# ============================================================

from decimal import Decimal
from .models import Approvisionnement, LigneAppro, Fournisseur, ModePaiementAppro, RetourAppro, LigneRetourAppro


class LigneApproEcritureSerializer(serializers.Serializer):
    produit = serializers.PrimaryKeyRelatedField(queryset=Produit.objects.filter(actif=True))
    quantite_recue = serializers.DecimalField(max_digits=10, decimal_places=3, min_value=Decimal("0.001"))
    prix_unitaire_achat = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"), required=False)
    prix_lot = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"), required=False)
    quantite_par_lot = serializers.DecimalField(max_digits=10, decimal_places=3, min_value=Decimal("0.001"), required=False)
    prix_vente = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"), required=False)
    date_peremption = serializers.DateField(required=False, allow_null=True)

    def validate(self, data):
        achat_lot = data.get("prix_lot") is not None or data.get("quantite_par_lot") is not None
        if achat_lot:
            if data.get("prix_lot") is None or data.get("quantite_par_lot") is None:
                raise serializers.ValidationError(
                    "Pour un achat par lot, le prix du lot ET la quantité par lot sont requis ensemble."
                )
        elif data.get("prix_unitaire_achat") is None:
            raise serializers.ValidationError("Indique un prix unitaire, ou un prix de lot avec sa quantité.")
        return data


class LigneApproLectureSerializer(serializers.ModelSerializer):
    produit_nom = serializers.StringRelatedField(source="produit", read_only=True)
    produit_unite_vente = serializers.CharField(source="produit.unite_vente", read_only=True)
    # Même mécanique que LigneVenteLectureSerializer : sans ça, le
    # frontend ne peut pas plafonner le retour à ce qu'il reste à rendre.
    quantite_retournee = serializers.SerializerMethodField()
    quantite_restante = serializers.SerializerMethodField()

    class Meta:
        model = LigneAppro
        fields = [
            "id", "produit", "produit_nom", "produit_unite_vente", "quantite_recue", "prix_unitaire_achat",
            "prix_lot", "quantite_par_lot", "quantite_retournee", "quantite_restante", "date_peremption",
        ]

    def get_quantite_retournee(self, obj):
        # Somme Python sur .all() : profite du prefetch_related de la vue
        # (avant : une requête SQL par ligne, 150 requêtes pour la liste).
        return sum((r.quantite for r in obj.retours.all()), Decimal("0"))

    def get_quantite_restante(self, obj):
        return obj.quantite_recue - self.get_quantite_retournee(obj)


def _appliquer_ligne_appro(appro, ligne):
    """
    Applique l'effet d'UNE ligne de réception sur son produit (stock +
    CUMP) et crée la LigneAppro correspondante. Facteur commun entre
    la création et la modification d'un approvisionnement — voir
    ApprovisionnementCreationSerializer.create() et
    ApprovisionnementModificationSerializer.update() qui l'appellent
    toutes les deux à l'intérieur d'un même verrou select_for_update().
    Renvoie le montant total de cette ligne (quantité × prix réel).
    """
    produit = Produit.objects.select_for_update().get(pk=ligne["produit"].pk)

    stock_avant = produit.quantite_stock
    prix_moyen_avant = produit.prix_achat_moyen
    quantite = ligne["quantite_recue"]

    # Calcul du prix unitaire réel, quel que soit le mode de saisie —
    # c'est CETTE valeur, jamais celle affichée côté app, qui sert de
    # source de vérité pour le CUMP.
    prix_lot_saisi = ligne.get("prix_lot")
    quantite_par_lot = ligne.get("quantite_par_lot")
    if prix_lot_saisi is not None and quantite_par_lot is not None:
        prix_lot = (prix_lot_saisi / quantite_par_lot).quantize(Decimal("0.01"))
    else:
        prix_lot = ligne["prix_unitaire_achat"]

    nouveau_stock = stock_avant + quantite
    # Decimal partout ici (jamais float) — cohérent avec la décision du
    # chapitre 4 sur la précision monétaire.
    valeur_totale = (stock_avant * prix_moyen_avant) + (quantite * prix_lot)
    nouveau_prix_moyen = (valeur_totale / nouveau_stock).quantize(Decimal("0.01"))

    date_peremption = ligne.get("date_peremption")
    LigneAppro.objects.create(
        appro=appro, produit=produit,
        quantite_recue=quantite, prix_unitaire_achat=prix_lot,
        prix_lot=prix_lot_saisi, quantite_par_lot=quantite_par_lot,
        date_peremption=date_peremption,
    )

    # Ici on assigne les valeurs déjà calculées en Python, pas via F()
    # — contrairement à la vente. Différence volontaire : le calcul du
    # CUMP a BESOIN de connaître la valeur exacte actuelle (pas juste
    # "soustraire X"), et select_for_update() nous garantit qu'aucune
    # autre transaction ne peut avoir changé cette ligne entre notre
    # lecture et notre écriture — le verrou remplace ici le rôle que
    # F() jouait pour la vente.
    produit.quantite_stock = nouveau_stock
    produit.prix_achat_moyen = nouveau_prix_moyen
    champs_modifies = ["quantite_stock", "prix_achat_moyen"]

    # Péremption : le produit garde la date du lot qui expire le plus tôt
    # parmi ce qui est encore en rayon (rayon vide -> la date du nouveau lot).
    if date_peremption is not None:
        if stock_avant <= 0 or produit.date_peremption is None or date_peremption < produit.date_peremption:
            produit.date_peremption = date_peremption
            champs_modifies.append("date_peremption")

    # Reçu au carton : le produit retient le conditionnement, l'app le
    # proposera à la réception suivante.
    if quantite_par_lot is not None and produit.unites_par_carton != quantite_par_lot:
        produit.unites_par_carton = quantite_par_lot
        champs_modifies.append("unites_par_carton")

    prix_vente_saisi = ligne.get("prix_vente")
    if prix_vente_saisi is not None:
        produit.prix_vente = prix_vente_saisi
        champs_modifies.append("prix_vente")

    produit.save(update_fields=champs_modifies)

    return quantite * prix_lot


def _calculer_montant_paye(mode, montant_paye_saisi, montant_total_calcule):
    """Partagé entre création et modification — même règle des trois
    modalités de paiement (comptant/tranche/crédit) dans les deux cas."""
    if mode == ModePaiementAppro.COMPTANT:
        return montant_total_calcule
    if mode == ModePaiementAppro.CREDIT:
        return Decimal("0")
    montant_paye_final = montant_paye_saisi or Decimal("0")
    if montant_paye_final > montant_total_calcule:
        raise serializers.ValidationError("Le montant payé dépasse le total de la réception.")
    return montant_paye_final


def verifier_appro_modifiable(appro):
    """
    Une réception ne peut être modifiée/annulée QUE si aucun de ses
    produits n'a bougé depuis (autre réception, vente ou ajustement de
    stock plus récent) — sinon le CUMP et le stock actuels dépendent de
    mouvements qu'on ne peut plus démêler proprement. Lève une
    ValidationError explicite (nommant le produit) sinon, plutôt que de
    risquer un stock/CUMP incohérent. Refuse aussi si elle a déjà un
    retour partiel (le stock actuel dépend alors aussi de ce retour, pas
    seulement de la réception d'origine) ou si elle est déjà annulée.
    """
    if appro.annulee:
        raise serializers.ValidationError("Cette réception est déjà annulée.")
    if appro.retours.exists():
        raise serializers.ValidationError(
            "Cette réception a déjà un retour partiel enregistré — impossible de la modifier ou de l'annuler."
        )
    for ligne in appro.lignes.select_related("produit").all():
        produit = ligne.produit
        plus_recente_appro = (
            LigneAppro.objects.filter(produit=produit, appro__date_reception__gt=appro.date_reception)
            .exists()
        )
        vente_posterieure = LigneVente.objects.filter(
            produit=produit, vente__transaction__date_heure__gt=appro.date_reception
        ).exists()
        ajustement_posterieur = AjustementStock.objects.filter(
            produit=produit, date_heure__gt=appro.date_reception
        ).exists()
        # Retours client/fournisseur et annulations de vente postérieurs :
        # ils ont aussi fait bouger le stock de ce produit depuis.
        retour_posterieur = (
            LigneRetour.objects.filter(
                ligne_vente__produit=produit, retour__date_heure__gt=appro.date_reception
            ).exists()
            or LigneRetourAppro.objects.filter(
                ligne_appro__produit=produit, retour__date_heure__gt=appro.date_reception
            ).exists()
            or TransactionCaisse.objects.filter(
                venteproduits__lignes__produit=produit, date_annulation__gt=appro.date_reception
            ).exists()
        )
        if plus_recente_appro or vente_posterieure or ajustement_posterieur or retour_posterieur:
            raise serializers.ValidationError(
                f"« {produit} » a bougé depuis cette réception (vente, ajustement ou "
                "autre réception plus récente) — impossible de la modifier ou de la supprimer."
            )


def inverser_effet_appro(appro):
    """
    Défait précisément l'effet d'une réception déjà enregistrée : pour
    chaque ligne, retire la quantité reçue du stock et reconstitue le
    CUMP d'AVANT cette réception (à partir de la valeur totale actuelle,
    en retirant exactement ce que cette ligne y avait ajouté), puis
    retire de la dette fournisseur ce que cette réception y avait ajouté.
    Ne fait rien de destructeur sur les lignes elles-mêmes — l'appelant
    (delete ou update) décide de les supprimer ensuite. À n'appeler
    qu'après verifier_appro_modifiable(appro).
    """
    for ligne in appro.lignes.all():
        produit = Produit.objects.select_for_update().get(pk=ligne.produit_id)
        stock_apres = produit.quantite_stock
        valeur_totale_apres = stock_apres * produit.prix_achat_moyen
        valeur_ligne = ligne.quantite_recue * ligne.prix_unitaire_achat

        stock_avant = stock_apres - ligne.quantite_recue
        valeur_totale_avant = valeur_totale_apres - valeur_ligne
        # Si plus aucun stock ne reste, il n'y a plus de moyenne
        # significative à reconstituer — on la laisse à 0 plutôt que de
        # diviser par zéro (cohérent avec un produit jamais reçu).
        prix_moyen_avant = (
            (valeur_totale_avant / stock_avant).quantize(Decimal("0.01"))
            if stock_avant > 0 else Decimal("0")
        )

        produit.quantite_stock = stock_avant
        produit.prix_achat_moyen = prix_moyen_avant
        produit.save(update_fields=["quantite_stock", "prix_achat_moyen"])

    montant_du_annule = appro.montant_total - appro.montant_paye
    if montant_du_annule > 0:
        fournisseur = Fournisseur.objects.select_for_update().get(pk=appro.fournisseur_id)
        fournisseur.solde_du = F("solde_du") - montant_du_annule
        fournisseur.save(update_fields=["solde_du"])


class ApprovisionnementCreationSerializer(serializers.Serializer):
    """
    POST /api/approvisionnements/
    {
      "fournisseur": 2,
      "lignes": [
        {"produit": 1, "quantite_recue": 20, "prix_unitaire_achat": "13500.00"}
      ]
    }
    """
    fournisseur = serializers.PrimaryKeyRelatedField(queryset=Fournisseur.objects.all())
    numero_facture = serializers.CharField(required=False, allow_blank=True, max_length=50)
    lignes = LigneApproEcritureSerializer(many=True)
    # Modalité de paiement du fournisseur pour cette réception — comptant
    # (tout payé maintenant), tranche (paiement partiel, reste dû) ou
    # crédit (rien payé, tout dû). Miroir du crédit client, mais côté achats.
    mode_paiement = serializers.ChoiceField(
        choices=ModePaiementAppro.choices, default=ModePaiementAppro.COMPTANT
    )
    montant_paye = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0"), required=False
    )

    def validate_lignes(self, value):
        if not value:
            raise serializers.ValidationError("Un approvisionnement doit contenir au moins une ligne.")
        return value

    def validate(self, data):
        mode = data.get("mode_paiement", ModePaiementAppro.COMPTANT)
        montant_paye = data.get("montant_paye")
        if mode == ModePaiementAppro.CREDIT and montant_paye:
            raise serializers.ValidationError(
                "Une réception à crédit ne peut pas avoir de montant payé."
            )
        if mode == ModePaiementAppro.TRANCHE and montant_paye is None:
            raise serializers.ValidationError(
                "Indique le montant payé maintenant pour un paiement en tranche."
            )
        return data

    def create(self, validated_data):
        lignes_data = validated_data.pop("lignes")
        mode = validated_data.get("mode_paiement", ModePaiementAppro.COMPTANT)

        with transaction.atomic():
            appro = Approvisionnement.objects.create(
                fournisseur=validated_data["fournisseur"],
                numero_facture=validated_data.get("numero_facture", ""),
                mode_paiement=mode,
            )

            montant_total_calcule = Decimal("0")
            for ligne in lignes_data:
                montant_total_calcule += _appliquer_ligne_appro(appro, ligne)

            montant_paye_final = _calculer_montant_paye(
                mode, validated_data.get("montant_paye"), montant_total_calcule
            )

            appro.montant_total = montant_total_calcule
            appro.montant_paye = montant_paye_final
            appro.save(update_fields=["montant_total", "montant_paye"])

            montant_du = montant_total_calcule - montant_paye_final
            if montant_du > 0:
                fournisseur = Fournisseur.objects.select_for_update().get(
                    pk=validated_data["fournisseur"].pk
                )
                fournisseur.solde_du = F("solde_du") + montant_du
                fournisseur.save(update_fields=["solde_du"])

            return appro


class ApprovisionnementModificationSerializer(ApprovisionnementCreationSerializer):
    """
    PATCH /api/approvisionnements/<pk>/ — même forme que la création,
    mais défait d'abord précisément l'effet de l'ancienne version avant
    d'appliquer la nouvelle (voir inverser_effet_appro), dans la même
    transaction. Refuse si la réception a bougé depuis (voir
    verifier_appro_modifiable) — même garde-fou que la suppression.
    """

    def update(self, appro, validated_data):
        lignes_data = validated_data.pop("lignes")
        mode = validated_data.get("mode_paiement", ModePaiementAppro.COMPTANT)

        with transaction.atomic():
            appro = Approvisionnement.objects.select_for_update().get(pk=appro.pk)
            verifier_appro_modifiable(appro)
            inverser_effet_appro(appro)
            appro.lignes.all().delete()

            appro.fournisseur = validated_data["fournisseur"]
            appro.numero_facture = validated_data.get("numero_facture", "")
            appro.mode_paiement = mode

            montant_total_calcule = Decimal("0")
            for ligne in lignes_data:
                montant_total_calcule += _appliquer_ligne_appro(appro, ligne)

            montant_paye_final = _calculer_montant_paye(
                mode, validated_data.get("montant_paye"), montant_total_calcule
            )

            appro.montant_total = montant_total_calcule
            appro.montant_paye = montant_paye_final
            appro.save(update_fields=["fournisseur", "numero_facture", "mode_paiement", "montant_total", "montant_paye"])

            montant_du = montant_total_calcule - montant_paye_final
            if montant_du > 0:
                fournisseur = Fournisseur.objects.select_for_update().get(
                    pk=validated_data["fournisseur"].pk
                )
                fournisseur.solde_du = F("solde_du") + montant_du
                fournisseur.save(update_fields=["solde_du"])

            return appro


class LigneRetourApproEcritureSerializer(serializers.Serializer):
    ligne_appro = serializers.PrimaryKeyRelatedField(queryset=LigneAppro.objects.all())
    quantite = serializers.DecimalField(max_digits=10, decimal_places=3, min_value=Decimal("0.001"))


class RetourApproCreationSerializer(serializers.Serializer):
    """
    POST /api/approvisionnements/<id>/retour/
    {
      "lignes": [{"ligne_appro": 12, "quantite": 2}],
      "commentaire": "Marchandise abîmée"
    }
    Le contexte doit fournir "appro" (déjà verrouillée par la vue) et
    "utilisateur". Contrairement à un retour de vente, pas de notion de
    caisse/espèces — le retour réduit le stock et, au prorata de la part
    à crédit d'origine, la dette envers ce fournisseur (voir create()).
    """
    lignes = LigneRetourApproEcritureSerializer(many=True)
    commentaire = serializers.CharField(required=False, allow_blank=True, max_length=255)

    def validate_lignes(self, value):
        if not value:
            raise serializers.ValidationError("Un retour doit contenir au moins une ligne.")
        return value

    def validate(self, data):
        appro = self.context["appro"]
        if appro.annulee:
            raise serializers.ValidationError("Cette réception est annulée, aucun retour n'est possible.")
        for ligne in data["lignes"]:
            if ligne["ligne_appro"].appro_id != appro.pk:
                raise serializers.ValidationError("Une des lignes indiquées n'appartient pas à cette réception.")
        ids = [ligne["ligne_appro"].pk for ligne in data["lignes"]]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Une même ligne de réception apparaît deux fois dans ce retour.")
        return data

    def create(self, validated_data):
        appro = self.context["appro"]
        utilisateur = self.context["utilisateur"]

        with transaction.atomic():
            montant_total = Decimal("0")
            lignes_pretes = []
            for ligne in validated_data["lignes"]:
                # select_for_update() verrouille la ligne le temps du
                # calcul de la quantité déjà retournée, pour empêcher
                # deux retours concurrents de dépasser la quantité reçue.
                ligne_appro = LigneAppro.objects.select_for_update().get(pk=ligne["ligne_appro"].pk)
                deja_retournee = ligne_appro.retours.aggregate(total=Sum("quantite"))["total"] or Decimal("0")
                restante = ligne_appro.quantite_recue - deja_retournee
                if ligne["quantite"] > restante:
                    raise serializers.ValidationError(
                        f"Impossible de retourner {ligne['quantite']} de {ligne_appro.produit.nom} "
                        f"— il n'en reste que {restante} à retourner sur cette ligne."
                    )
                montant_ligne = ligne_appro.prix_unitaire_achat * ligne["quantite"]
                montant_total += montant_ligne
                lignes_pretes.append((ligne_appro, ligne["quantite"]))

            retour = RetourAppro.objects.create(
                appro=appro, utilisateur=utilisateur,
                montant_total=montant_total, commentaire=validated_data.get("commentaire", ""),
            )
            for ligne_appro, quantite in lignes_pretes:
                LigneRetourAppro.objects.create(retour=retour, ligne_appro=ligne_appro, quantite=quantite)
                produit = Produit.objects.select_for_update().get(pk=ligne_appro.produit_id)
                # Une partie a pu être vendue depuis la réception : on ne
                # renvoie jamais plus que ce qui est réellement en rayon.
                if produit.quantite_stock < quantite:
                    raise serializers.ValidationError(
                        f"Stock insuffisant pour renvoyer {quantite} de {produit} "
                        f"(en stock : {produit.quantite_stock})."
                    )
                # Le stock diminue (la marchandise repart chez le
                # fournisseur) — le CUMP n'est volontairement pas
                # recalculé, même simplification que pour un retour
                # client côté vente (RetourVenteCreationSerializer).
                produit.quantite_stock = F("quantite_stock") - quantite
                produit.save(update_fields=["quantite_stock"])

            # Réduit la dette au prorata de la part à crédit d'origine de
            # cette réception (0 si elle était payée comptant) — même
            # logique que la part "mixte" de RetourVenteCreationSerializer.
            if appro.montant_total > 0:
                proportion_due = (appro.montant_total - appro.montant_paye) / appro.montant_total
                montant_a_deduire = (montant_total * proportion_due).quantize(Decimal("0.01"))
                if montant_a_deduire != 0:
                    fournisseur = Fournisseur.objects.select_for_update().get(pk=appro.fournisseur_id)
                    fournisseur.solde_du = F("solde_du") - montant_a_deduire
                    fournisseur.save(update_fields=["solde_du"])

            return retour


class RetourApproLectureSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)

    class Meta:
        model = RetourAppro
        fields = ["id", "numero", "appro", "utilisateur_nom", "date_heure", "montant_total", "commentaire"]


class ApprovisionnementLectureSerializer(serializers.ModelSerializer):
    lignes = LigneApproLectureSerializer(many=True, read_only=True)
    fournisseur_nom = serializers.StringRelatedField(source="fournisseur", read_only=True)
    retours = RetourApproLectureSerializer(many=True, read_only=True)

    class Meta:
        model = Approvisionnement
        fields = [
            "id", "numero", "date_reception", "fournisseur", "fournisseur_nom", "numero_facture", "lignes",
            "montant_total", "mode_paiement", "montant_paye", "annulee", "retours",
        ]


# ============================================================
# Chapitre 17 — Gestion des utilisateurs (créer des comptes caissiers)
# Deux objets à créer ensemble : le compte de connexion Django
# (username/password) ET le profil métier Utilisateur (nom/role).
# ============================================================

from django.contrib.auth.models import User
from .permissions import CLES_PERMISSIONS_VALIDES
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError


def valider_mot_de_passe(mot_de_passe, user=None, champ=None):
    """Applique AUTH_PASSWORD_VALIDATORS (longueur, mots de passe courants,
    tout-numérique, ressemblance avec l'identifiant) — make_password() et
    set_password() ne le font jamais d'eux-mêmes."""
    try:
        validate_password(mot_de_passe, user)
    except DjangoValidationError as e:
        messages = list(e.messages)
        raise serializers.ValidationError({champ: messages} if champ else messages)


class UtilisateurCreationSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)
    nom = serializers.CharField(max_length=100)
    telephone = serializers.CharField(max_length=20)
    role = serializers.PrimaryKeyRelatedField(queryset=Role.objects.all())
    # Uniquement pertinent pour un caissier — un admin a déjà tout
    # accès. Validé contre la liste blanche pour éviter qu'une clé
    # inventée ne s'accumule silencieusement en base.
    permissions_supplementaires = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("Cet identifiant est déjà utilisé.")
        return value

    def validate_permissions_supplementaires(self, value):
        invalides = [v for v in value if v not in CLES_PERMISSIONS_VALIDES]
        if invalides:
            raise serializers.ValidationError(f"Permission(s) inconnue(s) : {', '.join(invalides)}")
        return value

    def validate_telephone(self, value):
        if Utilisateur.objects.filter(telephone=value).exists():
            raise serializers.ValidationError("Ce téléphone est déjà utilisé par un autre compte.")
        return value

    def validate(self, data):
        valider_mot_de_passe(data["password"], User(username=data["username"]), champ="password")
        return data

    def create(self, validated_data):
        with transaction.atomic():
            # make_password() hache le mot de passe (PBKDF2 par défaut
            # avec Django) — jamais stocké en clair, même temporairement.
            user = User.objects.create(
                username=validated_data["username"],
                password=make_password(validated_data["password"]),
            )
            utilisateur = Utilisateur.objects.create(
                compte=user,
                nom=validated_data["nom"],
                telephone=validated_data["telephone"],
                role=validated_data["role"],
                permissions_supplementaires=validated_data.get("permissions_supplementaires", []),
            )
        return utilisateur


class ModifierPermissionsSerializer(serializers.Serializer):
    """Modifie UNIQUEMENT les permissions d'un compte existant (pas son mot de passe/nom)."""
    permissions_supplementaires = serializers.ListField(child=serializers.CharField())

    def validate_permissions_supplementaires(self, value):
        invalides = [v for v in value if v not in CLES_PERMISSIONS_VALIDES]
        if invalides:
            raise serializers.ValidationError(f"Permission(s) inconnue(s) : {', '.join(invalides)}")
        return value


class MonProfilSerializer(serializers.Serializer):
    """
    Auto-modification du profil connecté. Le nom/téléphone ne sont
    modifiables QUE par un admin (appliqué côté vue, pas ici) ; le mot
    de passe est ouvert aux deux rôles.
    """
    nom = serializers.CharField(max_length=100, required=False)
    telephone = serializers.CharField(max_length=20, required=False)
    nouveau_mot_de_passe = serializers.CharField(write_only=True, required=False, min_length=8)

    def validate_telephone(self, value):
        utilisateur = self.context.get("utilisateur")
        qs = Utilisateur.objects.filter(telephone=value)
        if utilisateur is not None:
            qs = qs.exclude(pk=utilisateur.pk)
        if qs.exists():
            raise serializers.ValidationError("Ce téléphone est déjà utilisé par un autre compte.")
        return value

    def validate_nouveau_mot_de_passe(self, value):
        utilisateur = self.context.get("utilisateur")
        valider_mot_de_passe(value, utilisateur.compte if utilisateur else None)
        return value


class UtilisateurEditionSerializer(serializers.Serializer):
    """
    Édition par un ADMIN d'un AUTRE compte (nom, téléphone, identifiant
    de connexion, mot de passe) — distinct de ModifierPermissionsSerializer
    (permissions uniquement) et de MonProfilSerializer (auto-édition).
    Tous les champs sont optionnels : seuls ceux envoyés sont modifiés.
    """
    nom = serializers.CharField(max_length=100, required=False)
    telephone = serializers.CharField(max_length=20, required=False)
    username = serializers.CharField(max_length=150, required=False)
    nouveau_mot_de_passe = serializers.CharField(write_only=True, required=False, min_length=8)

    def validate_username(self, value):
        # exclude=self.instance : permet de renvoyer le même identifiant
        # sans se le faire refuser comme "déjà utilisé" par soi-même.
        qs = User.objects.filter(username=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.compte_id)
        if qs.exists():
            raise serializers.ValidationError("Cet identifiant est déjà utilisé.")
        return value

    def validate_telephone(self, value):
        qs = Utilisateur.objects.filter(telephone=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ce téléphone est déjà utilisé par un autre compte.")
        return value

    def validate_nouveau_mot_de_passe(self, value):
        valider_mot_de_passe(value, self.instance.compte if self.instance else None)
        return value


# ============================================================
# Ajustement de stock — correction manuelle et motivée, distincte
# d'une vente (sort du stock) ou d'une réception (entre en stock
# ET affecte le CUMP). Un ajustement ne touche JAMAIS le CUMP.
# ============================================================

from .models import AjustementStock, MotifAjustement, RemboursementCredit


class AjustementStockCreationSerializer(serializers.Serializer):
    produit = serializers.PrimaryKeyRelatedField(queryset=Produit.objects.filter(actif=True))
    # DecimalField, pas IntegerField : une correction sur un produit au
    # poids peut être fractionnaire (-0.250 kg de casse constatée).
    delta = serializers.DecimalField(max_digits=10, decimal_places=3)
    motif = serializers.ChoiceField(choices=MotifAjustement.choices)
    commentaire = serializers.CharField(required=False, allow_blank=True, max_length=255)

    def validate_delta(self, value):
        if value == 0:
            raise serializers.ValidationError("Le delta ne peut pas être nul — indique une vraie correction.")
        return value

    def create(self, validated_data):
        utilisateur = self.context["utilisateur"]
        with transaction.atomic():
            produit = Produit.objects.select_for_update().get(pk=validated_data["produit"].pk)
            nouveau_stock = produit.quantite_stock + validated_data["delta"]
            if nouveau_stock < 0:
                raise serializers.ValidationError(
                    f"Impossible : stock actuel {produit.quantite_stock}, correction demandée {validated_data['delta']:+}."
                )
            ajustement = AjustementStock.objects.create(
                produit=produit, delta=validated_data["delta"], motif=validated_data["motif"],
                commentaire=validated_data.get("commentaire", ""), utilisateur=utilisateur,
            )
            # Affectation directe (pas F()) : select_for_update() a déjà
            # verrouillé la ligne, on connaît la valeur exacte à jour.
            produit.quantite_stock = nouveau_stock
            produit.save(update_fields=["quantite_stock"])
            return ajustement


class AjustementStockLectureSerializer(serializers.ModelSerializer):
    produit_nom = serializers.StringRelatedField(source="produit", read_only=True)
    produit_unite_vente = serializers.CharField(source="produit.unite_vente", read_only=True)
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)

    class Meta:
        model = AjustementStock
        fields = ["id", "produit", "produit_nom", "produit_unite_vente", "delta", "motif", "commentaire", "utilisateur_nom", "date_heure"]


# ============================================================
# Remboursement de crédit — réduit la dette d'un client
# (Client.solde_credit), avec trace de qui/quand/combien.
# ============================================================

class RemboursementCreditSerializer(serializers.Serializer):
    """
    POST /api/remboursements-credit/
    {
      "client": 3,
      "montant": "5000.00",
      "mode_paiement": "especes"     // optionnel, défaut espèces
    }
    En espèces, l'argent entre dans le tiroir : il faut une session de
    caisse ouverte, et le montant est compté dans son rapport Z.
    """
    client = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all())
    montant = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    mode_paiement = serializers.ChoiceField(choices=["especes", "wave", "orange_money"], default="especes")

    def validate(self, data):
        if data["montant"] > data["client"].solde_credit:
            raise serializers.ValidationError(
                f"Le montant dépasse la dette du client ({data['client'].solde_credit} F)."
            )
        return data

    def create(self, validated_data):
        utilisateur = self.context["utilisateur"]
        with transaction.atomic():
            # Relecture verrouillée : deux remboursements envoyés en même
            # temps (double clic) ne peuvent pas passer tous les deux sous la
            # dette réelle — validate() a lu une valeur non verrouillée.
            client = Client.objects.select_for_update().get(pk=validated_data["client"].pk)
            if validated_data["montant"] > client.solde_credit:
                raise serializers.ValidationError(
                    f"Le montant dépasse la dette du client ({client.solde_credit} F)."
                )
            session = None
            if validated_data["mode_paiement"] == "especes":
                session = SessionCaisse.objects.filter(
                    utilisateur=utilisateur, statut=StatutSession.OUVERTE
                ).first()
                if session is None:
                    raise serializers.ValidationError(
                        "Aucune session de caisse ouverte — ouvre la caisse pour encaisser un remboursement en espèces."
                    )
            RemboursementCredit.objects.create(
                client=client, montant=validated_data["montant"], utilisateur=utilisateur,
                mode_paiement=validated_data["mode_paiement"], session_caisse=session,
            )
            client.solde_credit = F("solde_credit") - validated_data["montant"]
            client.save(update_fields=["solde_credit"])
        client.refresh_from_db()
        return client


class RemboursementCreditLectureSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)

    class Meta:
        model = RemboursementCredit
        fields = ["id", "client", "montant", "mode_paiement", "utilisateur_nom", "date_heure"]


# ============================================================
# Paiement fournisseur — miroir de RemboursementCredit, côté achats :
# réduit Fournisseur.solde_du quand la superette règle une dette.
# ============================================================

from .models import PaiementFournisseur


class PaiementFournisseurSerializer(serializers.Serializer):
    """
    POST /api/paiements-fournisseur/
    {
      "fournisseur": 2,
      "montant": "5000.00"
    }
    """
    fournisseur = serializers.PrimaryKeyRelatedField(queryset=Fournisseur.objects.all())
    montant = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))

    def validate(self, data):
        if data["montant"] > data["fournisseur"].solde_du:
            raise serializers.ValidationError(
                f"Le montant dépasse la dette envers ce fournisseur ({data['fournisseur'].solde_du} F)."
            )
        return data

    def create(self, validated_data):
        utilisateur = self.context["utilisateur"]
        with transaction.atomic():
            fournisseur = Fournisseur.objects.select_for_update().get(pk=validated_data["fournisseur"].pk)
            if validated_data["montant"] > fournisseur.solde_du:
                raise serializers.ValidationError(
                    f"Le montant dépasse la dette envers ce fournisseur ({fournisseur.solde_du} F)."
                )
            PaiementFournisseur.objects.create(
                fournisseur=fournisseur, montant=validated_data["montant"], utilisateur=utilisateur
            )
            fournisseur.solde_du = F("solde_du") - validated_data["montant"]
            fournisseur.save(update_fields=["solde_du"])
        fournisseur.refresh_from_db()
        return fournisseur


class PaiementFournisseurLectureSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)

    class Meta:
        model = PaiementFournisseur
        fields = ["id", "fournisseur", "montant", "utilisateur_nom", "date_heure"]


# ============================================================
# Session de caisse — ouverture/fermeture, avec rapport Z à la
# fermeture (fond déclaré vs espèces réellement comptées).
# ============================================================

from django.utils import timezone
from django.db import models


def part_especes(transaction_caisse):
    """Espèces réellement entrées dans le tiroir pour cette transaction :
    tout le montant en mode espèces, la ligne espèces d'un paiement mixte,
    rien pour Wave/Orange Money/crédit."""
    if transaction_caisse.mode_paiement == "especes":
        return transaction_caisse.montant_total
    if transaction_caisse.mode_paiement == "mixte":
        return sum(
            (p.montant for p in transaction_caisse.paiements.all() if p.mode_paiement == "especes"),
            Decimal("0"),
        )
    if transaction_caisse.mode_paiement == "livraison":
        livraison = getattr(transaction_caisse, "livraison", None)
        if livraison is not None and livraison.encaisse and livraison.mode_encaissement == "especes":
            return livraison.montant_a_encaisser
    return Decimal("0")


def calculer_totaux_session(session):
    """
    Calcule les totaux d'une session de caisse — utilisé aussi bien pour
    l'affichage en direct (session encore ouverte, GET .../courante/) que
    pour figer le rapport Z à la fermeture. Ne modifie jamais la session.

    Chaque mouvement d'espèces compte dans la session où il a PHYSIQUEMENT
    eu lieu : une vente dans sa session, un retour/une annulation dans la
    session de la personne qui rend l'argent, un remboursement de crédit en
    espèces dans la session qui l'encaisse. Une vente annulée compte donc
    +X dans sa session et -X dans la session d'annulation (net 0 si c'est
    la même), jamais "disparue" d'une session déjà fermée.
    """
    # Ventes comptées : non annulées, ou annulées avec traçage de la session
    # d'annulation. Les annulations antérieures à ce traçage (session_annulation
    # nulle) restent exclues, comme avant, pour ne pas fausser l'historique.
    transactions = TransactionCaisse.objects.filter(session_caisse=session).filter(
        models.Q(annulee=False) | models.Q(session_annulation__isnull=False)
    )
    ventes_especes = transactions.filter(mode_paiement="especes").aggregate(
        total=Sum("montant_total")
    )["total"] or Decimal("0")
    # Part espèces des ventes en paiement mixte de cette session.
    ventes_especes += PaiementVente.objects.filter(
        mode_paiement="especes", vente__in=transactions.filter(mode_paiement="mixte")
    ).aggregate(total=Sum("montant"))["total"] or Decimal("0")

    retours_especes = RetourVente.objects.filter(session_caisse=session, affecte_caisse=True).aggregate(
        total=Sum("montant_total")
    )["total"] or Decimal("0")
    annulations_especes = TransactionCaisse.objects.filter(session_annulation=session).aggregate(
        total=Sum("montant_annulation_especes")
    )["total"] or Decimal("0")
    remboursements_credit_especes = RemboursementCredit.objects.filter(
        session_caisse=session, mode_paiement="especes"
    ).aggregate(total=Sum("montant"))["total"] or Decimal("0")
    # Argent des ventes payées à la livraison, rapporté par le livreur et
    # remis en espèces dans CETTE session.
    livraisons_especes = Livraison.objects.filter(
        session_encaissement=session, mode_encaissement="especes"
    ).aggregate(total=Sum("montant_a_encaisser"))["total"] or Decimal("0")

    montant_attendu = (
        session.fond_ouverture + ventes_especes + remboursements_credit_especes + livraisons_especes
        - retours_especes - annulations_especes
    )
    totaux = {
        "ventes_especes": ventes_especes,
        "livraisons_especes": livraisons_especes,
        "retours_especes": retours_especes,
        "annulations_especes": annulations_especes,
        "remboursements_credit_especes": remboursements_credit_especes,
        "montant_attendu": montant_attendu,
    }
    # Toujours au centime : selon le serveur MySQL, les SUM() peuvent revenir
    # avec des décimales parasites, que l'app renverrait ensuite telles
    # quelles (et que DecimalField(max_digits=10) refuserait).
    return {cle: Decimal(valeur).quantize(Decimal("0.01")) for cle, valeur in totaux.items()}


class SessionCaisseOuvertureSerializer(serializers.Serializer):
    """
    POST /api/sessions-caisse/ouvrir/
    { "fond_ouverture": "10000.00" }
    """
    fond_ouverture = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0"), required=False
    )

    def create(self, validated_data):
        utilisateur = self.context["utilisateur"]
        with transaction.atomic():
            # Verrou sur le profil : deux clics simultanés sur "Ouvrir la
            # caisse" sont sérialisés, le second voit la session du premier.
            Utilisateur.objects.select_for_update().get(pk=utilisateur.pk)
            if SessionCaisse.objects.filter(utilisateur=utilisateur, statut=StatutSession.OUVERTE).exists():
                raise serializers.ValidationError("Tu as déjà une session de caisse ouverte.")
            return SessionCaisse.objects.create(
                utilisateur=utilisateur,
                fond_ouverture=validated_data.get("fond_ouverture") or Decimal("0"),
            )


class SessionCaisseFermetureSerializer(serializers.Serializer):
    """
    POST /api/sessions-caisse/<id>/fermer/
    { "montant_compte": "45000.00", "commentaire": "RAS" }
    """
    montant_compte = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"))
    commentaire = serializers.CharField(required=False, allow_blank=True, max_length=255)

    def update(self, instance, validated_data):
        totaux = calculer_totaux_session(instance)
        instance.montant_attendu = totaux["montant_attendu"]
        instance.montant_compte = validated_data["montant_compte"]
        instance.ecart = validated_data["montant_compte"] - totaux["montant_attendu"]
        instance.commentaire_fermeture = validated_data.get("commentaire", "")
        instance.date_fermeture = timezone.now()
        instance.statut = StatutSession.FERMEE
        instance.save(update_fields=[
            "montant_attendu", "montant_compte", "ecart",
            "commentaire_fermeture", "date_fermeture", "statut",
        ])
        return instance


class SessionCaisseLectureSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)

    class Meta:
        model = SessionCaisse
        fields = [
            "id", "utilisateur", "utilisateur_nom", "date_ouverture", "fond_ouverture",
            "date_fermeture", "montant_compte", "montant_attendu", "ecart",
            "statut", "commentaire_fermeture",
        ]


# ============================================================
# Archivage de créance — voir le commentaire sur les modèles
# ArchiveCreanceClient/ArchiveCreanceFournisseur (models.py).
# ============================================================

from .models import ArchiveCreanceClient, ArchiveCreanceFournisseur


class ArchiveCreanceClientSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)

    class Meta:
        model = ArchiveCreanceClient
        fields = ["id", "date_archivage", "total_mis_a_credit", "total_rembourse", "utilisateur_nom"]


class ArchiveCreanceFournisseurSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)

    class Meta:
        model = ArchiveCreanceFournisseur
        fields = ["id", "date_archivage", "total_recu_a_credit", "total_paye", "utilisateur_nom"]

# ============================================================
# Inventaire physique
# ============================================================

from .models import Inventaire, LigneInventaire, StatutInventaire, Employe, PaiementSalaire, TypePaiementSalaire


class LigneInventaireLectureSerializer(serializers.ModelSerializer):
    produit_nom = serializers.StringRelatedField(source="produit", read_only=True)
    produit_unite_vente = serializers.CharField(source="produit.unite_vente", read_only=True)
    categorie_nom = serializers.CharField(source="produit.categorie.libelle", read_only=True)
    stock_theorique = serializers.SerializerMethodField()
    ecart = serializers.SerializerMethodField()
    valeur_ecart = serializers.SerializerMethodField()

    class Meta:
        model = LigneInventaire
        fields = [
            "id", "produit", "produit_nom", "produit_unite_vente", "categorie_nom",
            "quantite_comptee", "stock_theorique", "ecart", "valeur_ecart",
        ]

    # Inventaire en cours : comparé au stock ACTUEL (il bouge avec les ventes).
    # Inventaire validé : valeurs figées au moment de la validation.
    def _theorique(self, obj):
        return obj.stock_theorique if obj.stock_theorique is not None else obj.produit.quantite_stock

    def _cump(self, obj):
        return obj.prix_achat_moyen if obj.prix_achat_moyen is not None else obj.produit.prix_achat_moyen

    def get_stock_theorique(self, obj):
        return self._theorique(obj)

    def get_ecart(self, obj):
        return obj.quantite_comptee - self._theorique(obj)

    def get_valeur_ecart(self, obj):
        return ((obj.quantite_comptee - self._theorique(obj)) * self._cump(obj)).quantize(Decimal("0.01"))


class InventaireSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)
    lignes = LigneInventaireLectureSerializer(many=True, read_only=True)
    nb_lignes = serializers.SerializerMethodField()
    nb_ecarts = serializers.SerializerMethodField()
    valeur_ecarts = serializers.SerializerMethodField()

    class Meta:
        model = Inventaire
        fields = [
            "id", "libelle", "statut", "utilisateur_nom", "date_creation", "date_validation", "commentaire",
            "lignes", "nb_lignes", "nb_ecarts", "valeur_ecarts",
        ]
        read_only_fields = ["statut", "date_validation"]

    def _lignes(self, obj):
        return LigneInventaireLectureSerializer(obj.lignes.select_related("produit", "produit__categorie"), many=True).data

    def get_nb_lignes(self, obj):
        return obj.lignes.count()

    def get_nb_ecarts(self, obj):
        return sum(1 for l in self._lignes(obj) if Decimal(str(l["ecart"])) != 0)

    def get_valeur_ecarts(self, obj):
        return sum((Decimal(str(l["valeur_ecart"])) for l in self._lignes(obj)), Decimal("0"))


class LigneInventaireEcritureSerializer(serializers.Serializer):
    produit = serializers.PrimaryKeyRelatedField(queryset=Produit.objects.all())
    quantite_comptee = serializers.DecimalField(max_digits=10, decimal_places=3, min_value=Decimal("0"))

    def validate(self, data):
        produit = data["produit"]
        q = data["quantite_comptee"]
        if produit.unite_vente == "unite" and q != q.to_integral_value():
            raise serializers.ValidationError(f"{produit} se vend à l'unité : la quantité comptée doit être entière.")
        return data


def valider_inventaire(inventaire, utilisateur):
    """Transforme chaque écart compté en AjustementStock (motif comptage),
    fige stock théorique et CUMP sur les lignes, puis clôt l'inventaire."""
    from django.utils import timezone
    with transaction.atomic():
        inventaire = Inventaire.objects.select_for_update().get(pk=inventaire.pk)
        if inventaire.statut != StatutInventaire.EN_COURS:
            raise serializers.ValidationError("Cet inventaire est déjà validé.")
        lignes = list(inventaire.lignes.select_related("produit").order_by("produit_id"))
        if not lignes:
            raise serializers.ValidationError("Aucun produit compté : saisis au moins une quantité avant de valider.")
        for ligne in lignes:
            produit = Produit.objects.select_for_update().get(pk=ligne.produit_id)
            ligne.stock_theorique = produit.quantite_stock
            ligne.prix_achat_moyen = produit.prix_achat_moyen
            ligne.save(update_fields=["stock_theorique", "prix_achat_moyen"])
            delta = ligne.quantite_comptee - produit.quantite_stock
            if delta != 0:
                AjustementStock.objects.create(
                    produit=produit, delta=delta, motif=MotifAjustement.COMPTAGE,
                    commentaire=f"Inventaire n°{inventaire.pk}", utilisateur=utilisateur, inventaire=inventaire,
                )
                produit.quantite_stock = ligne.quantite_comptee
                produit.save(update_fields=["quantite_stock"])
        inventaire.statut = StatutInventaire.VALIDE
        inventaire.date_validation = timezone.now()
        inventaire.save(update_fields=["statut", "date_validation"])
        return inventaire


# ============================================================
# Employés et salaires
# ============================================================

def premier_du_mois(d):
    return d.replace(day=1)


class EmployeSerializer(serializers.ModelSerializer):
    paye_mois_courant = serializers.SerializerMethodField()
    reste_mois_courant = serializers.SerializerMethodField()
    utilisateur = serializers.PrimaryKeyRelatedField(
        queryset=Utilisateur.objects.all(), required=False, allow_null=True
    )
    utilisateur_username = serializers.CharField(source="utilisateur.compte.username", read_only=True, default=None)
    utilisateur_role = serializers.CharField(source="utilisateur.role_id", read_only=True, default=None)
    nom = serializers.CharField(max_length=100, required=False, allow_blank=True)

    class Meta:
        model = Employe
        fields = [
            "id", "utilisateur", "utilisateur_username", "utilisateur_role",
            "nom", "telephone", "poste", "salaire_mensuel", "date_embauche", "actif",
            "paye_mois_courant", "reste_mois_courant",
        ]

    def validate(self, data):
        utilisateur = data.get("utilisateur", getattr(self.instance, "utilisateur", None))
        if utilisateur is not None:
            deja = Employe.objects.filter(utilisateur=utilisateur)
            if self.instance is not None:
                deja = deja.exclude(pk=self.instance.pk)
            if deja.exists():
                raise serializers.ValidationError({"utilisateur": f"{utilisateur.nom} a déjà une fiche de paie."})
            # Nom et téléphone repris du compte quand ils ne sont pas saisis.
            if not (data.get("nom") or getattr(self.instance, "nom", "")):
                data["nom"] = utilisateur.nom
            if "telephone" not in data and not getattr(self.instance, "telephone", ""):
                data["telephone"] = utilisateur.telephone
        if not (data.get("nom") or getattr(self.instance, "nom", "")):
            raise serializers.ValidationError({"nom": "Le nom est requis (ou choisis un compte de l'app)."})
        return data

    def _paye(self, obj):
        from django.utils import timezone
        mois = premier_du_mois(timezone.localdate())
        return obj.paiements.filter(
            mois=mois, type_paiement__in=[TypePaiementSalaire.SALAIRE, TypePaiementSalaire.AVANCE]
        ).aggregate(total=Sum("montant"))["total"] or Decimal("0")

    def get_paye_mois_courant(self, obj):
        return self._paye(obj)

    def get_reste_mois_courant(self, obj):
        return max(Decimal("0"), obj.salaire_mensuel - self._paye(obj))


class PaiementSalaireSerializer(serializers.ModelSerializer):
    employe_nom = serializers.CharField(source="employe.nom", read_only=True)
    employe_poste = serializers.CharField(source="employe.poste", read_only=True)
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)

    class Meta:
        model = PaiementSalaire
        fields = [
            "id", "employe", "employe_nom", "employe_poste", "mois", "type_paiement", "montant",
            "mode_paiement", "date_paiement", "commentaire", "utilisateur_nom", "date_heure",
        ]
        read_only_fields = ["utilisateur_nom", "date_heure"]

    def validate_mode_paiement(self, value):
        if value not in ("especes", "wave", "orange_money", "virement"):
            raise serializers.ValidationError("Mode de paiement invalide.")
        return value

    def validate_mois(self, value):
        return premier_du_mois(value)

    def validate(self, data):
        employe = data.get("employe") or getattr(self.instance, "employe", None)
        type_paiement = data.get("type_paiement") or getattr(self.instance, "type_paiement", None)
        if employe is not None and type_paiement in (TypePaiementSalaire.SALAIRE, TypePaiementSalaire.AVANCE):
            mois = data.get("mois") or getattr(self.instance, "mois", None)
            deja = employe.paiements.filter(
                mois=mois, type_paiement__in=[TypePaiementSalaire.SALAIRE, TypePaiementSalaire.AVANCE]
            )
            if self.instance is not None:
                deja = deja.exclude(pk=self.instance.pk)
            deja = deja.aggregate(total=Sum("montant"))["total"] or Decimal("0")
            reste = employe.salaire_mensuel - deja
            if data["montant"] > reste:
                raise serializers.ValidationError(
                    f"Il ne reste que {reste:.0f} F à verser à {employe.nom} pour ce mois "
                    f"(salaire {employe.salaire_mensuel:.0f} F, déjà versé {deja:.0f} F). "
                    "Utilise « Prime » pour un montant en plus."
                )
        return data


# ============================================================
# Livraisons et livreurs
# ============================================================

class LivreurSerializer(serializers.ModelSerializer):
    employe_nom = serializers.CharField(source="employe.nom", read_only=True, default=None)
    nb_livraisons = serializers.SerializerMethodField()
    nb_en_cours = serializers.SerializerMethodField()
    total_du = serializers.SerializerMethodField()
    total_paye = serializers.SerializerMethodField()
    solde_du = serializers.SerializerMethodField()

    class Meta:
        model = Livreur
        fields = [
            "id", "nom", "telephone", "type_livreur", "moyen", "employe", "employe_nom",
            "remuneration_par_course", "actif", "nb_livraisons", "nb_en_cours", "total_du", "total_paye", "solde_du",
        ]

    def get_nb_livraisons(self, obj):
        return obj.livraisons.filter(statut=StatutLivraison.LIVREE).count()

    def get_nb_en_cours(self, obj):
        return obj.livraisons.filter(statut__in=[StatutLivraison.EN_ATTENTE, StatutLivraison.EN_COURS]).count()

    def get_total_du(self, obj):
        return obj.livraisons.filter(statut=StatutLivraison.LIVREE).aggregate(
            t=Sum("remuneration_livreur"))["t"] or Decimal("0")

    def get_total_paye(self, obj):
        return obj.paiements.aggregate(t=Sum("montant"))["t"] or Decimal("0")

    def get_solde_du(self, obj):
        return self.get_total_du(obj) - self.get_total_paye(obj)


class LivraisonSerializer(serializers.ModelSerializer):
    livreur_nom = serializers.CharField(source="livreur.nom", read_only=True, default=None)
    livreur_telephone = serializers.CharField(source="livreur.telephone", read_only=True, default=None)
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)
    vente = serializers.SerializerMethodField()

    class Meta:
        model = Livraison
        fields = [
            "id", "numero", "vente", "statut", "livreur", "livreur_nom", "livreur_telephone", "adresse", "contact_nom",
            "contact_telephone", "instructions", "frais", "frais_a_charge", "remuneration_livreur",
            "paiement_a_la_livraison", "montant_a_encaisser", "encaisse", "mode_encaissement", "date_encaissement",
            "utilisateur_nom", "date_creation", "date_depart", "date_fin", "motif_echec", "historique",
        ]

    def get_vente(self, obj):
        return TransactionCaisseLectureSerializer(obj.vente).data


class PaiementLivreurSerializer(serializers.ModelSerializer):
    livreur_nom = serializers.CharField(source="livreur.nom", read_only=True)
    utilisateur_nom = serializers.StringRelatedField(source="utilisateur", read_only=True)

    class Meta:
        model = PaiementLivreur
        fields = ["id", "livreur", "livreur_nom", "montant", "mode_paiement", "date_paiement", "commentaire",
                  "utilisateur_nom", "date_heure"]
        read_only_fields = ["date_heure"]

    def validate(self, data):
        livreur = data["livreur"]
        solde = LivreurSerializer().get_solde_du(livreur)
        if data["montant"] > solde:
            raise serializers.ValidationError(
                f"On ne doit que {solde:.0f} F à {livreur.nom} (courses livrées moins paiements déjà faits)."
            )
        return data


def action_livraison(livraison, action, utilisateur, donnees):
    """Fait avancer une livraison d'une étape, avec verrou et traçabilité.
    action : assigner | depart | livree | echec | encaisser."""
    from django.utils import timezone as tz
    with transaction.atomic():
        livraison = Livraison.objects.select_for_update().select_related("vente", "livreur").get(pk=livraison.pk)
        if livraison.vente.annulee and action != "encaisser":
            raise serializers.ValidationError("La vente a été annulée : cette livraison est close.")
        terminee = livraison.statut in (StatutLivraison.LIVREE, StatutLivraison.ECHOUEE, StatutLivraison.ANNULEE)

        if action == "assigner":
            if terminee:
                raise serializers.ValidationError("Livraison déjà terminée.")
            try:
                livreur = Livreur.objects.get(pk=donnees.get("livreur"), actif=True)
            except (Livreur.DoesNotExist, ValueError, TypeError):
                raise serializers.ValidationError({"livreur": "Choisis un livreur actif."})
            livraison.livreur = livreur
            remuneration = donnees.get("remuneration_livreur")
            livraison.remuneration_livreur = (
                Decimal(str(remuneration)) if remuneration not in (None, "")
                else remuneration_par_defaut(livreur, livraison.frais)
            )
            ajouter_historique(livraison, "Livreur assigné", utilisateur,
                               f"{livreur.nom} · rémunération {livraison.remuneration_livreur:.0f} F")
        elif action == "depart":
            if livraison.statut != StatutLivraison.EN_ATTENTE:
                raise serializers.ValidationError("Seule une livraison en attente peut partir.")
            if livraison.livreur is None:
                raise serializers.ValidationError("Assigne d'abord un livreur.")
            livraison.statut = StatutLivraison.EN_COURS
            livraison.date_depart = tz.now()
            ajouter_historique(livraison, "Parti en livraison", utilisateur, livraison.livreur.nom)
        elif action == "livree":
            if livraison.statut not in (StatutLivraison.EN_ATTENTE, StatutLivraison.EN_COURS):
                raise serializers.ValidationError("Cette livraison est déjà terminée.")
            if livraison.livreur is None:
                raise serializers.ValidationError("Assigne d'abord le livreur qui a livré.")
            livraison.statut = StatutLivraison.LIVREE
            livraison.date_fin = tz.now()
            if livraison.date_depart is None:
                livraison.date_depart = livraison.date_fin
            ajouter_historique(livraison, "Livrée au client", utilisateur, donnees.get("commentaire", ""))
        elif action == "echec":
            if livraison.statut not in (StatutLivraison.EN_ATTENTE, StatutLivraison.EN_COURS):
                raise serializers.ValidationError("Cette livraison est déjà terminée.")
            motif = (donnees.get("motif") or "").strip()
            if not motif:
                raise serializers.ValidationError({"motif": "Indique pourquoi la livraison a échoué."})
            livraison.statut = StatutLivraison.ECHOUEE
            livraison.date_fin = tz.now()
            livraison.motif_echec = motif
            ajouter_historique(livraison, "Livraison échouée", utilisateur, motif)
        elif action == "encaisser":
            if not livraison.paiement_a_la_livraison:
                raise serializers.ValidationError("Cette vente a déjà été payée en caisse.")
            if livraison.encaisse:
                raise serializers.ValidationError("L'argent de cette livraison a déjà été remis en caisse.")
            if livraison.statut != StatutLivraison.LIVREE:
                raise serializers.ValidationError("Marque d'abord la livraison comme livrée.")
            mode = donnees.get("mode_paiement", "especes")
            if mode not in ("especes", "wave", "orange_money"):
                raise serializers.ValidationError({"mode_paiement": "Mode invalide."})
            session = SessionCaisse.objects.filter(utilisateur=utilisateur, statut=StatutSession.OUVERTE).first()
            if session is None:
                raise serializers.ValidationError("Ouvre ta caisse pour y remettre l'argent de la livraison.")
            livraison.encaisse = True
            livraison.mode_encaissement = mode
            livraison.session_encaissement = session
            livraison.date_encaissement = tz.now()
            ajouter_historique(livraison, "Argent remis en caisse", utilisateur,
                               f"{livraison.montant_a_encaisser:.0f} F · {mode}")
        else:
            raise serializers.ValidationError("Action inconnue.")
        livraison.save()
        return livraison
