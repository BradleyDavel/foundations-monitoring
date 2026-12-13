<p align="center">
  <img src="assets/foundations-brick.webp" width="148" alt="Foundations">
</p>

<h1 align="center">FOUNDATIONS · Monitoring</h1>

<p align="center">Uma stack Grafana para métricas, logs, traces e perfis do Kubernetes.</p>

<p align="center">
  <a href="../README.md#what-runs-where"><img src="https://img.shields.io/badge/Observability-Grafana-f46800?style=flat-square" alt="Observability · Grafana"></a>
</p>

<p align="center">
  <a href="../README.md">English</a> &nbsp;·&nbsp; <a href="README.es.md">Español</a> &nbsp;·&nbsp; <a href="README.fr.md">Français</a> &nbsp;·&nbsp; <strong>Português (Brasil)</strong> &nbsp;·&nbsp; <a href="README.zh-CN.md">简体中文</a>
</p>

## Arquitetura

O Grafana consulta os serviços do cluster central. O Mimir armazena métricas, o Loki recebe logs, o Tempo recebe traces e o Pyroscope recebe perfis. O Alloy coleta dados em cada cluster remoto e os encaminha aos serviços de armazenamento da região correspondente.

## Primeiros passos

Na raiz do repositório, gere os manifestos no modo central para a região do Reino Unido.

~~~sh
MODE=central REGION=uk helmfile template --skip-deps
~~~

Use `MODE=spoke` para implantar os coletores em um cluster remoto ou `REGION=us` para usar a configuração dos Estados Unidos. Antes de executar `helmfile apply`, confirme o contexto do Kubernetes, revise os [valores do chart](../deploy/chart/values.yaml) e configure `global.clusterName`, `global.accountName` e `global.environment`.

O [Argo CD](../README.md#argo-cd) usa o chart Helm diretamente. Defina o modo e os valores regionais na Application. Confira os [endpoints centrais](../README.md#central-endpoints), incluindo a associação da zona DNS privada às VPCs que enviam os dados.

[Documentação completa em inglês](../README.md)

## Contribuir

Contribuições são bem-vindas. Descreva a mudança e como você a verificou. [Abrir um pull request](https://github.com/BradleyDavel/foundations-monitoring/pulls).
