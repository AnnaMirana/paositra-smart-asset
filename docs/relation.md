utilisateur(0,n) <-> fournisseur (1,1)
            (0,n) <-> entree (1,1)
            (0,n) <-> ligne_entree (1,1)
            (0,n) <-> bon_sortie (1,1)
            (0,n) <-> mouvement (1,1)

Categorie (1,n) <-> type_article (1,1)

type_article(1,n)<->article(1,1)
            (1,n)<->fournisseur(1,n)
            (1,n)<->entree(1,n)
            (1,n)<->bon_sortie(1,n)
            (1,n)<->mouvement(1,n)
            (1,n)<->direction(1,n)

article(1,1)<->categorie(1,n)
        (1,1)<->(1,n) fournisseur
        <!-- (1,1)<->(1,n) entree
        (1,1)<->(1,n) ligne_entree
        (1,1)<->(1,n) bon_sortie
        (1,1)<->(1,n) ligne_sortie --> pour ces 4 la je suis pas sure si c est utilse ou juste avec liaison type_article et et ces 3 entités c'est bon
        (1,n)<->(1,n) mouvement
        (1,1)<->(1,n) direction

fournisseur(1,n)<->(1,n) categorie
            (1,n)<->(1,n) entree
            (1,n)<->(1,n) mouvement

entree(1,n)<->(1,n)categorie
    (1,n)<->(1,1) ligne_entree
    (1,n)<->(0,n) mouvement

categorie(1,n)<->(0,1)ligne_entree

ligne_entree(0,1)<->(1,n) type_article
            (0,n)<->(1,n) article

bon_sortie(1,n)<->(1,n) categorie
            (1,n)<->(1,1) ligne_sortie
            (0,1)<->(1,1) sortie
            (1,1)<->(1,n) direction

sortie(1,1)<->(0,n) utilisateur
        (1,n)<->(0,n) categorie
        (1,n)<->(0,n) type_article
        (1,n)<->(0,1) article
        (1,n)<->(1,1) ligne_sortie
        (1,n)<->(0,n) mouvement
        (1,1)<->(1,n) direction
        
ligne_sortie(1,1)<->(0,n)utilisateur
            (1,1)<->(1,n) categorie
            (0,1)<->(1,n) type_article
            (0,1)<->(1,n) direction

donc dans articles tout est la , mais on doit quand meme faire le suvis donc , clicable aussi les refs des articles pour voir si il est sorti quand , et dans quel entité(nom)
historique matériel individuel reste mais les consommable  peuvent etre reinitialiser(par an/bouton reset pour admin) , donc , pour les matériels individuel telle que ordi portable on doit avoir l'historique complet aussi quand on clique sur un matériel depuis son arrivé et tous ces mouvements et chauque annee sera réinitialisé sinon trop de place, quand a ceux qui ne sont pas individuel donc consommable , c'est la meme chose mais juste accompagné d'un bouton reset qui permet de réinitialisé quand on veut 
auditeur peux regarder toutes les historiques par agences , ou en global
demandeur pou upload docc bs, came quand c'est sorti
came seule peut upload les docs pour l entrée
export fichier de l'état pour chaque fichier
entité et demandeur relié 
demandeur remplacé par type_entité
dans l'interface rajouter direct la permission à l'admin de rajouter des catégories , types , etc directement via l'nterface et non dans l'admin django
nom,prenom,matricul pour les logins pour voir les suivis 
pour dsid on laisse mais apres dans dca , on partage en 2 catégories le dsid clique sur qui des dca peux le voir(dga ou dg sinon il peut mettre direct en came et ne passe pas par dca)
Erreur lors de l'autorisation : Cette ligne a déjà été traitée par le DSID. j ai ca car le demandeur a mis 3 lignes , ordi , confirmer , imprimante confirme mais diminuer , et enfin l encre stock erreur stock 0 du coup , et ca arrive pas vers dca, et quand je reclique en tant que dsid pour envoyer ça blque et envoie cette ligne du début



Sinon voici une autre porposition : intégrer un Ia externe gratuit aussi pour le rendre plus optimale, pour pouvoir répondre à des questions qui ne sont peut etre pas là comme ça on a les 2 , moteurs manuelles et optimale et un mini IA aussi