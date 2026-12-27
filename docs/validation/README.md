# Validation médicale

**État : non validé.** Personne de qualifié n'a encore relu le contenu.

[`dossier-validation-medicale.html`](dossier-validation-medicale.html) contient tout ce que l'assistant peut afficher
ou décider : consignes affichées à côté du texte de la fiche, questions, enchaînements, messages dans les quatre langues, et les choix de l'équipe à
trancher en premier. Chaque bloc a ses cases à cocher, et la dernière page est à signer.

## Faire relire

1. Trouver une personne qualifiée : médecin urgentiste, SAMU, Protection civile ou formateur en premiers secours.
   Pour l'arabe et la darija, elle doit aussi lire ces langues.
2. Ouvrir le fichier dans un navigateur et l'imprimer, ou l'enregistrer en PDF (Ctrl+P).
3. Lui montrer aussi l'application, et les [résultats de l'évaluation](../evaluation/protocol.md) : un bon texte ne
   suffit pas si l'assistant choisit le mauvais protocole.
4. Corriger les textes ou les règles, puis relancer `python scripts/build_review_pack.py`.
5. Garder la page signée. Elle vaut pour l'**empreinte** écrite dessus : si l'empreinte change, il faut relire ce qui
   a changé.

Le message « non validé médicalement » du bilan copié ou imprimé ne doit être retiré qu'après cette étape. Il n'est plus affiché sous le
champ de saisie, à la demande de l'équipe.
Un test bloque l'intégration si le dossier n'est plus à jour avec le code.
