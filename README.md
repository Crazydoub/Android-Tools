# Android Tools — boîte à outils ADB

Application Windows (Python 3, **aucune dépendance Python**) qui pilote un téléphone Android via adb, avec une interface web locale.

## Démarrage
1. Sur le téléphone : Options pour les développeurs → **Débogage USB** (accepter la clé RSA). L'application guide ces étapes.
2. Double-cliquer `Lancer.bat` (ou `python main.py`) : l'interface s'ouvre dans votre navigateur (serveur local 127.0.0.1 uniquement, protégé par jeton).
3. Si adb manque, l'application propose de l'installer (platform-tools officiels Google, avec votre accord).

## Pages
| Page | Contenu |
|---|---|
| Accueil | Batterie, stockage, mémoire + actions en un clic (plus rapide, libérer de l'espace, économiser la batterie, ne pas déranger, mode présentation, tout remettre normal) |
| Réglages rapides | Interrupteurs (Wi-Fi, Bluetooth, avion…), luminosité, volume, taille du texte, animations, alimentation |
| Applications | 3 onglets : *Mes applications* (ouvrir, arrêter, pause, remettre à zéro, désinstaller…), *Installer un APK* (glisser-déposer multiple, options, sauvegarde de tous les APK), *Permissions* (caméra, micro, position… par appli) |
| Photos et fichiers | Sauvegarde des photos vers le PC, explorateur, envoi par glisser-déposer |
| Écran à distance | 3 modes : **flux vidéo H.264 dans la page** (WebCodecs, via le serveur scrcpy, sans rien de plus à installer), aperçu simple, ws-scrcpy ; captures et enregistrement vidéo |
| Messages automatiques | Assistant en 3 étapes (qui / quoi / envoyer) |
| Tous les réglages | Tous les `settings`, recherche instantanée, catégories, 3 niveaux d'explication (Documenté ≈ 370 réglages / Déduit du nom / Non documenté), alerte + confirmation renforcée pour les réglages sensibles, sauvegarde et restauration |
| Santé du téléphone | Note de santé, alertes (chaleur, stockage, batterie), historique en courbes, applications les plus gourmandes |
| SMS et e-mails | Détecte les applis SMS/e-mail installées (Messages, Gmail, Outlook…) ; lit les SMS (si le téléphone l'autorise), brouillons et envoi SMS ; brouillons d'e-mail et notifications mail (Android ne permet pas de lire les e-mails par adb) |
| Répertoire | Contacts par compte (Gmail, Samsung, téléphone, WhatsApp…), onglets par lettre, recherche, ajout, modification, changement d'emplacement (Gmail/Samsung/téléphone), détection des doublons et fusion, suppression ; les numéros des SMS sont liés au répertoire |
| Root et bootloader | Information seule : état du bootloader, root déjà présent, Knox (Samsung), risques ; ne modifie rien |
| Notifications | Notifications du téléphone sur le PC (actualisation auto, notifications navigateur) |
| Automatisation | Profils (Travail, Nuit, Voyage…) personnalisables et tâches planifiées (photos, sauvegarde, profils) |
| Sécurité et vie privée | Audit : qui peut utiliser caméra, micro, position, contacts, SMS |
| Outils avancés | ~90 actions ADB, terminal |
| Connexion | Appareils, Wi-Fi sans câble, outils adb |

Les termes techniques (noms de paquets, clés de réglages, commandes) restent affichés en petit sous chaque libellé ; la case « Détails techniques » les masque.

## Accessibilité
Navigation clavier, lien « Aller au contenu », rôles ARIA, boutons A−/A+, thème clair/sombre, contraste élevé, respect de « réduire les animations ». Préférences mémorisées.

## Messages automatiques
- Contacts lus via `content://com.android.contacts` (ou import CSV `nom;numéro`).
- Variables : `{prenom} {nom} {nom_complet} {date} {heure}`.
- Canaux : SMS via l'appli Messages (le bouton Envoyer est détecté par `uiautomator`), SMS direct `service isms` (expérimental, varie selon Android), WhatsApp (`wa.me`).
- Sécurités : **simulation par défaut**, confirmation avec exemple, délais aléatoires (≥ 3 s), plafond quotidien, liste d'exclusion, bouton Arrêt, journal CSV dans `logs/`.
- Contraintes : écran du téléphone allumé et déverrouillable (pas de PIN), l'app reste ouverte pendant une campagne programmée.
- À n'utiliser que pour des destinataires qui s'attendent au message : le spam est illégal et fait bloquer numéro/compte.

## Tests
`python -m unittest discover -s tests`

## Limites connues
Non testé sur un vrai appareil (aucun connecté pendant le développement) : l'envoi d'SMS/WhatsApp dépend de l'appli Messages et de la langue — faites d'abord un essai sur votre propre numéro. Certaines ROM (Xiaomi, etc.) exigent « Débogage USB (paramètres de sécurité) » pour lire les contacts ou simuler des touches.

## Premier lancement
Un assistant propose d'installer en une confirmation les composants manquants : adb (Google), scrcpy et Node.js (via winget) et ws-scrcpy (optionnel, GitHub). Rien n'est téléchargé sans votre accord ; l'écran en direct fonctionne sans Node ni ws-scrcpy.

## Copyright
© 2026 Crazydoub — Crazymakers. Tous droits réservés. Site : https://crazymakers.fr — [YouTube](https://www.youtube.com/@Crazymakers) · [TikTok](https://www.tiktok.com/@crazymakers) · [Instagram](https://www.instagram.com/crazymakers/)
