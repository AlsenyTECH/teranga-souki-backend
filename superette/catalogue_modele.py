# fichier: superette/catalogue_modele.py
#
# Liste des rayons de la boutique, fournie par la propriétaire : catégories,
# sous-catégories et types de produits vendus. Elle sert à :
# - créer d'un clic les catégories et sous-catégories du catalogue ;
# - proposer le nom du produit pendant la saisie (« mayo » -> Mayonnaise) et
#   le ranger tout seul dans la bonne sous-catégorie.
# Un type (Mayonnaise) devient autant de produits qu'il y a de marques et de
# formats vendus : « Mayonnaise 500 g · Lesieur », « Mayonnaise 250 g · Amora ».

CATALOGUE_MODELE = [
    {"libelle": "Boissons et jus", "sous_categories": [
        {"libelle": "Jus de fruits", "types": [
            "Jus d'ananas", "Jus de mangue", "Jus d'orange", "Jus de pomme", "Jus de raisin", "Jus de pêche",
            "Jus de poire", "Jus de goyave", "Jus de fraise", "Jus de fruits rouges", "Jus de banane",
            "Jus de citron", "Jus de papaye", "Jus de coco", "Jus multifruits", "Mélange de fruits",
        ]},
        {"libelle": "Jus locaux et naturels", "types": [
            "Jus de bissap", "Jus de bouye", "Jus de gingembre", "Jus de tamarin", "Jus de ditakh",
            "Jus de madd", "Jus de corossol", "Jus de baobab",
        ]},
        {"libelle": "Nectars et boissons fruitées", "types": [
            "Nectar d'ananas", "Nectar de mangue", "Nectar d'orange", "Nectar de pêche", "Nectar multifruits",
            "Boisson aromatisée aux fruits",
        ]},
        {"libelle": "Autres boissons", "types": [
            "Eau minérale", "Eau gazeuse", "Soda", "Boisson énergisante", "Boisson maltée", "Thé glacé",
            "Limonade", "Sirop à diluer",
        ]},
    ]},
    {"libelle": "Pâtes alimentaires", "sous_categories": [
        {"libelle": "Pâtes courtes", "types": [
            "Macaroni", "Coquillettes", "Penne", "Fusilli", "Farfalle", "Torti", "Pâtes en coquilles",
        ]},
        {"libelle": "Pâtes longues", "types": ["Spaghetti", "Linguine", "Tagliatelles", "Vermicelles"]},
        {"libelle": "Autres pâtes", "types": ["Nouilles", "Lasagnes", "Pâtes spéciales", "Pâtes complètes"]},
    ]},
    {"libelle": "Farines et semoules", "types": [
        "Farine de blé", "Farine de mil", "Farine de maïs", "Farine de riz", "Farine pâtissière",
        "Farine boulangère", "Semoule de blé", "Semoule de maïs", "Couscous de blé", "Couscous de mil",
        "Farine enrichie",
    ]},
    {"libelle": "Céréales et petit-déjeuner", "sous_categories": [
        {"libelle": "Céréales", "types": [
            "Corn Flakes", "Céréales au chocolat", "Céréales au miel", "Céréales fourrées", "Muesli", "Granola",
        ]},
        {"libelle": "Produits de petit-déjeuner", "types": [
            "Flocons d'avoine", "Porridge", "Bouillie instantanée", "Céréales infantiles",
        ]},
    ]},
    {"libelle": "Conserves alimentaires", "sous_categories": [
        {"libelle": "Légumes en conserve", "types": [
            "Petits pois", "Maïs doux", "Haricots verts", "Haricots blancs", "Haricots rouges",
            "Macédoine de légumes", "Champignons", "Carottes", "Tomates pelées",
        ]},
        {"libelle": "Poissons en conserve", "types": ["Thon", "Sardines", "Maquereaux", "Autre poisson en conserve"]},
        {"libelle": "Fruits en conserve", "types": ["Ananas", "Pêches", "Cocktail de fruits", "Salade de fruits"]},
        {"libelle": "Autres conserves", "types": [
            "Concentré de tomate", "Purée de tomate", "Lait de coco", "Autre préparation en conserve",
        ]},
    ]},
    {"libelle": "Sauces et condiments", "sous_categories": [
        {"libelle": "Sauces", "types": [
            "Ketchup", "Mayonnaise", "Moutarde", "Sauce barbecue", "Sauce piquante", "Sauce burger",
            "Sauce salade", "Sauce tomate", "Sauce soja",
        ]},
        {"libelle": "Condiments", "types": [
            "Cornichons", "Olives vertes", "Olives noires", "Câpres", "Oignons marinés", "Piments conservés",
        ]},
        {"libelle": "Assaisonnements", "types": [
            "Sel fin", "Gros sel", "Sel de mer", "Poivre", "Ail en poudre", "Paprika", "Curry",
            "Mélange d'épices", "Bouillon cube",
        ]},
    ]},
    {"libelle": "Produits laitiers", "sous_categories": [
        {"libelle": "Laits", "types": [
            "Lait en poudre", "Lait concentré sucré", "Lait concentré non sucré", "Lait UHT", "Lait entier",
            "Lait demi-écrémé", "Lait aromatisé",
        ]},
        {"libelle": "Fromages", "types": [
            "Fromage fondu", "Fromage en portions", "Fromage à tartiner", "Fromage râpé", "Fromage en tranches",
            "Mozzarella", "Cheddar", "Fromage en bloc",
        ]},
        {"libelle": "Autres produits laitiers", "types": [
            "Beurre", "Margarine", "Crème fraîche", "Crème liquide", "Yaourt", "Dessert lacté",
        ]},
    ]},
    {"libelle": "Produits à tartiner et confitures", "types": [
        "Pâte à tartiner chocolatée", "Pâte à tartiner noisette", "Confiture de fraise", "Confiture d'abricot",
        "Confiture de framboise", "Confiture de mangue", "Confiture d'orange", "Miel", "Sirop",
        "Beurre de cacahuète",
    ]},
    {"libelle": "Charcuterie et produits carnés", "types": [
        "Saucisson", "Salami", "Mortadelle", "Jambon", "Saucisses", "Merguez", "Blanc de poulet",
        "Autre charcuterie",
    ]},
    {"libelle": "Biscuits et gâteaux", "sous_categories": [
        {"libelle": "Biscuits", "types": [
            "Biscuits au chocolat", "Biscuits fourrés", "Biscuits nature", "Biscuits sablés",
            "Biscuits à la vanille", "Biscuits au lait", "Biscuits salés",
        ]},
        {"libelle": "Gâteaux et pâtisseries", "types": [
            "Madeleines", "Cake", "Génoise", "Gaufrettes", "Biscuit roulé", "Petits gâteaux emballés",
        ]},
    ]},
    {"libelle": "Confiseries et snacks", "types": [
        "Bonbons", "Chewing-gum", "Sucettes", "Chocolat", "Barre chocolatée", "Chips", "Cacahuètes",
        "Noix de cajou", "Pop-corn", "Biscuits apéritifs",
    ]},
    {"libelle": "Produits sucrés et ingrédients de cuisine", "types": [
        "Sucre en poudre", "Sucre en morceaux", "Sucre vanillé", "Cacao en poudre", "Chocolat pâtissier",
        "Levure chimique", "Levure boulangère", "Vanille", "Arôme alimentaire", "Préparation pour dessert",
    ]},
]
