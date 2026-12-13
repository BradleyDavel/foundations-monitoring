<p align="center">
  <img src="assets/foundations-brick.webp" width="148" alt="Foundations">
</p>

<h1 align="center">FOUNDATIONS · Monitoring</h1>

<p align="center">Una pila de Grafana para métricas, registros, trazas y perfiles de Kubernetes.</p>

<p align="center">
  <a href="../README.md#what-runs-where"><img src="https://img.shields.io/badge/Observability-Grafana-f46800?style=flat-square" alt="Observability · Grafana"></a>
</p>

<p align="center">
  <a href="../README.md">English</a> &nbsp;·&nbsp; <strong>Español</strong> &nbsp;·&nbsp; <a href="README.fr.md">Français</a> &nbsp;·&nbsp; <a href="README.pt-BR.md">Português (Brasil)</a> &nbsp;·&nbsp; <a href="README.zh-CN.md">简体中文</a>
</p>

## Arquitectura

Grafana consulta los servicios del clúster central. Mimir almacena métricas, Loki recibe registros, Tempo recibe trazas y Pyroscope recibe perfiles. Alloy recoge datos en cada clúster remoto y los envía a los servicios de almacenamiento de su región.

## Primeros pasos

Desde la raíz del repositorio, renderiza la configuración central para la región del Reino Unido.

~~~sh
MODE=central REGION=uk helmfile template --skip-deps
~~~

Usa `MODE=spoke` para desplegar los colectores en un clúster remoto, o `REGION=us` para la configuración de Estados Unidos. Antes de ejecutar `helmfile apply`, verifica el contexto de Kubernetes, revisa los [valores del chart](../deploy/chart/values.yaml) y configura `global.clusterName`, `global.accountName` y `global.environment`.

[Argo CD](../README.md#argo-cd) usa el chart de Helm directamente. Define el modo y los valores regionales en la Application. Revisa los [endpoints centrales](../README.md#central-endpoints), incluida la asociación de la zona DNS privada a las VPC que envían datos.

[Documentación completa en inglés](../README.md)

## Contribuir

Las contribuciones son bienvenidas. Describe el cambio y cómo lo comprobaste. [Abrir una solicitud de cambios](https://github.com/BradleyDavel/foundations-monitoring/pulls).
