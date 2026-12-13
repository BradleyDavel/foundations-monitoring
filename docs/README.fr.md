<p align="center">
  <img src="assets/foundations-brick.webp" width="148" alt="Foundations">
</p>

<h1 align="center">FOUNDATIONS · Monitoring</h1>

<p align="center">Une stack Grafana pour les métriques, journaux, traces et profils Kubernetes.</p>

<p align="center">
  <a href="../README.md#what-runs-where"><img src="https://img.shields.io/badge/Observability-Grafana-f46800?style=flat-square" alt="Observability · Grafana"></a>
</p>

<p align="center">
  <a href="../README.md">English</a> &nbsp;·&nbsp; <a href="README.es.md">Español</a> &nbsp;·&nbsp; <strong>Français</strong> &nbsp;·&nbsp; <a href="README.pt-BR.md">Português (Brasil)</a> &nbsp;·&nbsp; <a href="README.zh-CN.md">简体中文</a>
</p>

## Architecture

Grafana interroge les services du cluster central. Mimir stocke les métriques, Loki reçoit les journaux, Tempo reçoit les traces et Pyroscope reçoit les profils. Alloy collecte les données de chaque cluster distant et les transmet aux services de stockage de sa région.

## Démarrage

Depuis la racine du dépôt, générez les manifestes du mode central pour la région britannique.

~~~sh
MODE=central REGION=uk helmfile template --skip-deps
~~~

Utilisez `MODE=spoke` pour déployer les collecteurs dans un cluster distant, ou `REGION=us` pour la configuration américaine. Avant d’exécuter `helmfile apply`, vérifiez le contexte Kubernetes, examinez les [valeurs du chart](../deploy/chart/values.yaml) et renseignez `global.clusterName`, `global.accountName` et `global.environment`.

[Argo CD](../README.md#argo-cd) utilise directement le chart Helm. Configurez le mode et les valeurs régionales dans l’Application. Vérifiez les [points d’accès centraux](../README.md#central-endpoints), notamment l’association de la zone DNS privée aux VPC qui envoient les données.

[Documentation complète en anglais](../README.md)

## Contribuer

Les contributions sont les bienvenues. Décrivez le changement et comment vous l’avez vérifié. [Ouvrir une pull request](https://github.com/BradleyDavel/foundations-monitoring/pulls).
