# Template Simplex: {Nome da Tela}

## 📄 Metadados
- **Rota Base:** `/rota-da-tela`
- **HUs que influenciam esta tela:**
  - [HUXX - Nome da HU](link)
  - [HUYY - Nome da HU](link)

---

## 🏗️ Layout Base
- **Componente Wrapper:** (Ex: `<app-page-layout>`, `<div class="container-fluid">`)
- **Containers Principais:** (Ex: Grid 12 colunas, Sidebar + Content)

---

## 🧩 Componentes Visuais (Marcação)
*(Descreva a estrutura de grids, filtros, modais e componentes de formulário referenciando o `prototype-rules.md`)*

### Exemplo de Estrutura:

1. TituloJanela (id: `titulo-janela-exemplo` | titulo: `GESTÃO DE EXEMPLO` | subTitulo: `Listar Itens`)
2. PesquisaAvancada (id: `pesquisa-avancada-exemplo` | placeholder: `Informe o nome ou CPF...`)
   1. Linha 1
      1. **Nome** (CampoTexto | id: `nome` | tam: 6 | placeholder: `Informe o nome completo...`)
      2. **Status** (CampoSelect | id: `status` | tam: 6 | placeholder: `Selecione um status...`)
3. Lista (id: `grid-exemplo`)
   1. **ID** (Campo: `id` | tam: 10% | Alinhamento: `center` | orderby: `não` | defaultorderby: `1`)
   2. **Nome** (Campo: `nome` | tam: 50% | Alinhamento: `left` | orderby: `não`)
   3. **Status** (Campo: `status` | tam: 20% | Alinhamento: `center`)
   4. **Ações** (Tipo: `acoes` | Campo: `acoes` | tam: 20% | Alinhamento: `center`)
   5. Ações da Grid
      1. **Visualizar** (Ícone: `icone-visualizar` | tooltip: `Visualizar registro` | acao: `visualizar` | id: `btn-visualizar`)
      2. **Editar** (Ícone: `icone-editar` | tooltip: `Editar registro` | acao: `editar` | id: `btn-editar`)
4. Ações de Topo
   1. **Nova Ocorrência** (BotaoPrimario | acao: `abre componente [Modal-Nova-Ocorrencia]`)

---

## 🚦 Estados da Tela
*(Lista de mocks e variações de estado gerenciados pelo MockStateService)*

1. **Estado Inicial (Tabela Vazia):** Exibe ilustração de 'Nenhum registro encontrado'.
2. **Estado com Dados:** Carrega o mock `*-data.ts` e exibe a tabela populada.
3. **Estado de Erro:** Exibe banner/toast de erro na busca.
