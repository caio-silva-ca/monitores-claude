import json
import shutil
import tempfile
import textwrap
import unittest
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from ferramentas.configuracao import (
    RAIZ,
    ErroDeConfiguracao,
    carregar_monitor,
    carregar_scorecard,
    validar_tudo,
)
from ferramentas.consulta import consulta_dos_filtros, montar_consulta
from ferramentas.execucao import (
    ErroDeExecucao,
    descartar_teste,
    gerar_planilha,
    preparar,
    resultado_do_teste,
    situacao,
)
from ferramentas.central import buscar, html_para_texto
from ferramentas.nota import calcular_nota

SCORECARD = """\
---
nome: Exemplo
limite_aprovacao: 80
peso_veredito: 50
criterios:
  - nome: A
    peso: 60
    opcoes:
      - {rotulo: Sim, valor: 100}
      - {rotulo: Não, valor: 0}
  - nome: B
    peso: 30
    opcoes:
      - {rotulo: Sim, valor: 100}
      - {rotulo: Parcial, valor: 50}
      - {rotulo: Não se aplica, valor: nao_pontuado}
  - nome: C
    peso: 10
    critico: true
    opcoes:
      - {rotulo: Sim, valor: 100}
      - {rotulo: Não, valor: 0}
---
## A
Descrição de A.

## B
Descrição de B.

## C
Descrição de C.
"""

MONITOR = """\
---
nome: Exemplo
scorecard: exemplo
atendente: so_fin
status: ativo
filtros:
  assunto: [Financeiro]
  tags: ["Tag d'aspas"]
---
Sinalize quando o cliente falar de exemplo.
"""


class Repositorio:
    """Um repositório temporário com o doc da query de referência e as pastas de configuração."""

    def __init__(self):
        self.raiz = Path(tempfile.mkdtemp())
        (self.raiz / "docs").mkdir()
        shutil.copy(RAIZ / "docs" / "conversas-no-bigquery.md", self.raiz / "docs")
        (self.raiz / "scorecards").mkdir()
        (self.raiz / "monitores").mkdir()

    def escrever(self, caminho: str, texto: str) -> Path:
        arquivo = self.raiz / caminho
        arquivo.write_text(textwrap.dedent(texto), encoding="utf-8")
        return arquivo

    def apagar(self):
        shutil.rmtree(self.raiz, ignore_errors=True)


class TestNota(unittest.TestCase):
    def setUp(self):
        self.repo = Repositorio()
        self.scorecard = carregar_scorecard(self.repo.escrever("scorecards/exemplo.md", SCORECARD))

    def tearDown(self):
        self.repo.apagar()

    def test_exemplo_do_fin_da_85(self):
        # 100×60 + 50×30 + 100×10 sobre 100 = 85%
        # Sem cobertura deixa o Veredito fora da conta
        resultado = calcular_nota(self.scorecard, {"A": "Sim", "B": "Parcial", "C": "Sim"}, "Sem cobertura")
        self.assertAlmostEqual(resultado.nota, 85.0)
        self.assertTrue(resultado.aprovada)

    def test_critico_reprovado_zera(self):
        resultado = calcular_nota(self.scorecard, {"A": "Sim", "B": "Sim", "C": "Não"}, "Correta")
        self.assertEqual(resultado.nota, 0.0)
        self.assertFalse(resultado.aprovada)
        self.assertEqual(resultado.zerada_por, "C")

    def test_nao_pontuado_fica_fora_da_conta(self):
        # (0×60 + 100×10) / 70 = 14,3%
        resultado = calcular_nota(self.scorecard, {"A": "Não", "B": "Não se aplica", "C": "Sim"}, "Sem cobertura")
        self.assertAlmostEqual(resultado.nota, 1000 / 70)
        self.assertFalse(resultado.aprovada)

    def test_limite_de_aprovacao_e_inclusivo(self):
        texto = SCORECARD.replace("limite_aprovacao: 80", "limite_aprovacao: 85")
        scorecard = carregar_scorecard(self.repo.escrever("scorecards/outro.md", texto))
        resultado = calcular_nota(scorecard, {"A": "Sim", "B": "Parcial", "C": "Sim"}, "Sem cobertura")
        self.assertTrue(resultado.aprovada)

    def test_opcao_inexistente_e_recusada(self):
        with self.assertRaises(ValueError):
            calcular_nota(self.scorecard, {"A": "Talvez", "B": "Sim", "C": "Sim"}, "Correta")

    def test_criterio_faltando_e_recusado(self):
        with self.assertRaises(ValueError):
            calcular_nota(self.scorecard, {"A": "Sim", "B": "Sim"}, "Correta")

    def test_veredito_correta_e_parcial_entram_com_peso_veredito(self):
        escolhas = {"A": "Sim", "B": "Parcial", "C": "Sim"}
        # (8500 + 100×50) / 150 = 90%
        self.assertAlmostEqual(calcular_nota(self.scorecard, escolhas, "Correta").nota, 90.0)
        # (8500 + 50×50) / 150 = 73,3%
        resultado = calcular_nota(self.scorecard, escolhas, "Parcialmente correta")
        self.assertAlmostEqual(resultado.nota, 11000 / 150)
        self.assertFalse(resultado.aprovada)

    def test_veredito_incorreta_zera(self):
        resultado = calcular_nota(self.scorecard, {"A": "Sim", "B": "Sim", "C": "Sim"}, "Incorreta")
        self.assertEqual(resultado.nota, 0.0)
        self.assertEqual(resultado.zerada_por, "Veredito")
        self.assertFalse(resultado.aprovada)

    def test_contradicao_torna_incorreta_e_zera(self):
        resultado = calcular_nota(self.scorecard, {"A": "Sim", "B": "Sim", "C": "Sim"}, "Correta", contradicao=True)
        self.assertEqual(resultado.veredito, "Incorreta")
        self.assertEqual(resultado.nota, 0.0)

    def test_sem_cobertura_nao_e_incorreta(self):
        resultado = calcular_nota(self.scorecard, {"A": "Sim", "B": "Sim", "C": "Sim"}, "Sem cobertura")
        self.assertEqual(resultado.veredito, "Sem cobertura")
        self.assertEqual(resultado.nota, 100.0)

    def test_veredito_inexistente_e_recusado(self):
        with self.assertRaises(ValueError):
            calcular_nota(self.scorecard, {"A": "Sim", "B": "Sim", "C": "Sim"}, "Errada")


class TestValidacao(unittest.TestCase):
    def setUp(self):
        self.repo = Repositorio()
        self.repo.escrever("scorecards/exemplo.md", SCORECARD)

    def tearDown(self):
        self.repo.apagar()

    def erros_do_monitor(self, texto):
        caminho = self.repo.escrever("monitores/m.md", texto)
        with self.assertRaises(ErroDeConfiguracao) as contexto:
            carregar_monitor(caminho, self.repo.raiz)
        return "\n".join(contexto.exception.erros)

    def erros_do_scorecard(self, texto):
        caminho = self.repo.escrever("scorecards/s.md", texto)
        with self.assertRaises(ErroDeConfiguracao) as contexto:
            carregar_scorecard(caminho)
        return "\n".join(contexto.exception.erros)

    def test_exemplos_do_repositorio_sao_validos(self):
        self.assertEqual(validar_tudo(RAIZ), [])

    def test_monitor_valido(self):
        monitor, scorecard = carregar_monitor(self.repo.escrever("monitores/m.md", MONITOR), self.repo.raiz)
        self.assertEqual(monitor.scorecard, "exemplo")
        self.assertEqual(scorecard.nome, "Exemplo")
        self.assertIn("Sinalize", monitor.criterios_sinalizacao)

    def test_scorecard_referenciado_que_nao_existe(self):
        erros = self.erros_do_monitor(MONITOR.replace("scorecard: exemplo", "scorecard: sumiu"))
        self.assertIn("Scorecard referenciado não existe", erros)

    def test_status_invalido(self):
        erros = self.erros_do_monitor(MONITOR.replace("status: ativo", "status: pausado"))
        self.assertIn("status inválido", erros)

    def test_atendente_invalido(self):
        erros = self.erros_do_monitor(MONITOR.replace("atendente: so_fin", "atendente: so_humano"))
        self.assertIn("atendente precisa ser", erros)

    def test_filtro_desconhecido(self):
        erros = self.erros_do_monitor(MONITOR.replace("  assunto:", "  canal: [Chat]\n  assunto:"))
        self.assertIn("filtro desconhecido: canal", erros)

    def test_filtro_texto_com_expressao_invalida(self):
        erros = self.erros_do_monitor(MONITOR.replace("  assunto:", "  texto: [\"dupl(ic\"]\n  assunto:"))
        self.assertIn("filtro texto: expressão inválida", erros)

    def test_monitor_sem_criterios_de_sinalizacao(self):
        erros = self.erros_do_monitor(MONITOR.replace("Sinalize quando o cliente falar de exemplo.\n", ""))
        self.assertIn("faltam os Critérios de sinalização", erros)

    def test_criterio_com_menos_de_2_opcoes(self):
        texto = SCORECARD.replace("      - {rotulo: Não, valor: 0}\n  - nome: B", "  - nome: B", 1)
        self.assertIn('critério "A": precisa de pelo menos 2 opções', self.erros_do_scorecard(texto))

    def test_peso_fora_de_0_a_100(self):
        for peso in ("101", "-1", "alto"):
            with self.subTest(peso=peso):
                texto = SCORECARD.replace("peso: 60", f"peso: {peso}")
                self.assertIn('critério "A": peso precisa ser um número de 0 a 100', self.erros_do_scorecard(texto))

    def test_opcao_com_valor_invalido(self):
        texto = SCORECARD.replace("valor: nao_pontuado", "valor: 150")
        self.assertIn('opção "Não se aplica" precisa valer de 0 a 100', self.erros_do_scorecard(texto))

    def test_critico_sem_opcao_de_zero(self):
        texto = SCORECARD.replace("{rotulo: Não, valor: 0}\n---", "{rotulo: Não, valor: 50}\n---")
        self.assertIn("um critério crítico precisa de uma opção que vale 0%", self.erros_do_scorecard(texto))

    def test_criterio_sem_descricao_no_corpo(self):
        texto = SCORECARD.replace("## B\nDescrição de B.\n", "")
        self.assertIn('falta a descrição no corpo, numa seção "## B"', self.erros_do_scorecard(texto))

    def test_peso_veredito_obrigatorio_de_0_a_100(self):
        for linha in ("", "peso_veredito: 101\n"):
            with self.subTest(linha=linha):
                texto = SCORECARD.replace("peso_veredito: 50\n", linha)
                self.assertIn("peso_veredito precisa ser um número de 0 a 100", self.erros_do_scorecard(texto))

    def test_nome_veredito_e_reservado(self):
        texto = SCORECARD.replace("  - nome: A\n", "  - nome: Veredito\n").replace("## A\n", "## Veredito\n")
        self.assertIn("é reservado ao Veredito", self.erros_do_scorecard(texto))

    def test_limite_de_aprovacao_fora_de_0_a_100(self):
        texto = SCORECARD.replace("limite_aprovacao: 80", "limite_aprovacao: 120")
        self.assertIn("limite_aprovacao precisa ser um número de 0 a 100", self.erros_do_scorecard(texto))


class TestConsulta(unittest.TestCase):
    def setUp(self):
        self.repo = Repositorio()
        self.repo.escrever("scorecards/exemplo.md", SCORECARD)

    def tearDown(self):
        self.repo.apagar()

    def consulta(self, texto=MONITOR):
        monitor, _ = carregar_monitor(self.repo.escrever("monitores/m.md", texto), self.repo.raiz)
        return montar_consulta(monitor, self.repo.raiz)

    def test_so_select_sem_declare_e_sem_limite(self):
        sql = self.consulta()
        self.assertNotIn("DECLARE", sql)
        self.assertNotRegex(sql, r"\binicio\b")
        self.assertNotIn("LIMIT 100", sql)
        self.assertTrue(sql.rstrip().endswith("ORDER BY RAND()"))

    def test_conversas_so_com_humano_nunca_entram(self):
        for atendente in ("so_fin", "fin_e_humano", "qualquer"):
            with self.subTest(atendente=atendente):
                sql = self.consulta(MONITOR.replace("atendente: so_fin", f"atendente: {atendente}"))
                self.assertIn("WHERE a.ai_agent_participated", sql)

    def test_tipo_de_atendente(self):
        self.assertIn("AND NOT t.tem_humano", self.consulta())
        sql = self.consulta(MONITOR.replace("atendente: so_fin", "atendente: fin_e_humano"))
        self.assertIn("AND t.tem_humano", sql)
        sql = self.consulta(MONITOR.replace("atendente: so_fin", "atendente: qualquer"))
        self.assertNotIn("t.tem_humano  --", sql)

    def test_filtros_estruturados_com_aspas_escapadas(self):
        sql = self.consulta()
        self.assertIn("AND a.subjects IN ('Financeiro')", sql)
        self.assertIn("WHERE tag IN ('Tag d\\'aspas')", sql)

    def test_transcricao_cortada(self):
        sql = self.consulta()
        self.assertIn("LEFT(t.transcricao, 40000) AS transcricao", sql)
        self.assertIn("AS transcricao_cortada", sql)

    def test_teste_por_ids_busca_so_os_ids_e_diz_se_passa_nos_filtros(self):
        monitor, _ = carregar_monitor(self.repo.escrever("monitores/m.md", MONITOR), self.repo.raiz)
        sql = montar_consulta(monitor, self.repo.raiz, ids=["215477102876811", " 215477106261435 "])
        self.assertIn(
            "AND CAST(t.intercom_conversation_id AS STRING) IN ('215477102876811', '215477106261435')", sql
        )
        self.assertIn("INTERVAL 90 DAY", sql)
        self.assertNotIn("ORDER BY RAND()", sql)
        self.assertIn("COALESCE(NOT t.tem_humano, FALSE) AND COALESCE(a.subjects IN ('Financeiro'), FALSE)", sql)
        self.assertIn("AS passa_filtros", sql)
        self.assertNotIn("\n  AND a.subjects IN", sql)  # os filtros não cortam no teste por IDs

    def test_filtro_texto_procura_nas_mensagens_do_cliente(self):
        self.assertNotIn("texto_cliente", self.consulta())
        sql = self.consulta(MONITOR.replace("  assunto:", "  texto: [duplic, \"n[aã]o reconhe\"]\n  assunto:"))
        self.assertIn("texto_cliente AS (", sql)
        self.assertIn("WHERE autor_tipo = 'user'", sql)
        self.assertIn("REGEXP_CONTAINS(corpo, '(?i)(?:duplic)|(?:n[aã]o reconhe)')", sql)
        self.assertLess(sql.index("texto_cliente AS ("), sql.index("atributos AS ("))
        self.assertIn(
            "AND t.intercom_conversation_id IN (SELECT intercom_conversation_id FROM texto_cliente)", sql
        )

    def test_filtro_texto_no_teste_por_ids_entra_em_passa_filtros(self):
        texto = MONITOR.replace("  assunto:", "  texto: [duplic]\n  assunto:")
        monitor, _ = carregar_monitor(self.repo.escrever("monitores/m.md", texto), self.repo.raiz)
        sql = montar_consulta(monitor, self.repo.raiz, ids=["215477102876811"])
        self.assertIn("texto_cliente AS (", sql)
        self.assertIn(
            "COALESCE(t.intercom_conversation_id IN (SELECT intercom_conversation_id FROM texto_cliente), FALSE)",
            sql,
        )

    def test_consulta_dos_filtros_com_tema(self):
        sem_tema = consulta_dos_filtros()
        self.assertNotIn("tema", sem_tema)
        self.assertIn("WHERE subjects IS NOT NULL", sem_tema)
        com_tema = consulta_dos_filtros("nota fiscal|d'a")
        self.assertIn("REGEXP_CONTAINS(LOWER(body), 'nota fiscal|d\\'a')", com_tema)
        self.assertIn("JOIN tema USING (intercom_conversation_id)", com_tema)
        self.assertIn("IFNULL(subjects, '(vazio)')", com_tema)
        self.assertIn("SELECT 'total', 'total'", com_tema)

    def test_id_que_nao_e_numero_e_recusado(self):
        monitor, _ = carregar_monitor(self.repo.escrever("monitores/m.md", MONITOR), self.repo.raiz)
        with self.assertRaises(ValueError):
            montar_consulta(monitor, self.repo.raiz, ids=["215477102876811", "abc"])


class TestExecucao(unittest.TestCase):
    def setUp(self):
        self.repo = Repositorio()
        self.repo.escrever("scorecards/exemplo.md", SCORECARD)
        self.monitor = self.repo.escrever("monitores/m.md", MONITOR)
        self.saida = Path(tempfile.mkdtemp())
        self.agora = datetime.fromisoformat("2026-12-04T10:30-03:00")

    def tearDown(self):
        self.repo.apagar()
        shutil.rmtree(self.saida, ignore_errors=True)

    def preparar(self, alvo=100):
        return preparar(self.monitor, alvo=alvo, destino=self.saida, agora=self.agora, raiz=self.repo.raiz)

    @staticmethod
    def conversa(posicao, sinalizada, opcoes=("Sim", "Parcial", "Sim"), veredito="Correta",
                 contradicao=False, tipo="so_fin"):
        conversa = {
            "posicao": posicao,
            "intercom_conversation_id": str(215000000000000 + posicao),
            "link": f"https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/{215000000000000 + posicao}",
            "tipo_conversa": tipo,
            "sinalizada": sinalizada,
            "justificativa_sinalizacao": "motivo",
            "criterios": [],
        }
        if sinalizada:
            conversa["criterios"] = [
                {"criterio": nome, "opcao": opcao, "justificativa": f"porque {nome}"}
                for nome, opcao in zip("ABC", opcoes)
            ]
            artigos = [] if veredito == "Sem cobertura" else [
                {"titulo": "Artigo X", "link": "https://ajuda.contaazul.com/hc/pt-br/articles/1", "editado_em": "2026-11-10"}
            ]
            conversa["verificacao"] = {"veredito": veredito, "justificativa": "conferido", "artigos": artigos}
            conversa["contradicao"] = {"houve": contradicao, "trechos": "Fin: A. Humano: B." if contradicao else ""}
        return conversa

    def gravar_lote(self, pasta, nome, conversas):
        (pasta / nome).write_text(json.dumps({"conversas": conversas}), encoding="utf-8")

    def test_monitor_arquivado_e_recusado(self):
        self.repo.escrever("monitores/m.md", MONITOR.replace("status: ativo", "status: arquivado"))
        with self.assertRaises(ErroDeExecucao):
            self.preparar()

    def test_preparar_cria_pasta_com_consulta(self):
        pasta = self.preparar()
        self.assertEqual(pasta.name, "m-2026-12-04-1030")
        self.assertIn("ORDER BY RAND()", (pasta / "consulta.sql").read_text(encoding="utf-8"))

    def test_situacao_conta_sinalizadas_e_lacunas(self):
        pasta = self.preparar(alvo=2)
        self.gravar_lote(pasta, "lote-000.json", [self.conversa(0, True), self.conversa(1, False)])
        self.gravar_lote(pasta, "lote-003.json", [self.conversa(3, True)])
        estado = situacao(pasta)
        self.assertEqual(estado["julgadas"], 3)
        self.assertEqual(estado["sinalizadas"], 2)
        self.assertEqual(estado["faltam"], 0)
        self.assertEqual(estado["proxima_posicao"], 4)
        self.assertEqual(estado["lacunas"], [2])

    def test_posicao_julgada_duas_vezes_e_recusada(self):
        pasta = self.preparar()
        self.gravar_lote(pasta, "lote-000.json", [self.conversa(0, False)])
        self.gravar_lote(pasta, "lote-001.json", [self.conversa(0, False)])
        with self.assertRaises(ErroDeExecucao):
            situacao(pasta)

    def test_opcao_que_nao_existe_e_recusada(self):
        pasta = self.preparar()
        self.gravar_lote(pasta, "lote-000.json", [self.conversa(0, True, ("Sim", "Talvez", "Sim"))])
        with self.assertRaises(ErroDeExecucao):
            situacao(pasta)

    def test_lote_sem_verificacao_e_recusado(self):
        pasta = self.preparar()
        conversa = self.conversa(0, True)
        del conversa["verificacao"]
        self.gravar_lote(pasta, "lote-000.json", [conversa])
        with self.assertRaises(ErroDeExecucao):
            situacao(pasta)

    def test_veredito_com_artigo_e_contradicao_coerentes(self):
        casos = {
            "veredito inexistente": self.conversa(0, True, veredito="Errada"),
            "Incorreta sem Artigo": self.conversa(0, True, veredito="Incorreta"),
            "Contradição em só Fin": self.conversa(0, True, contradicao=True),
        }
        casos["Incorreta sem Artigo"]["verificacao"]["artigos"] = []
        for nome, conversa in casos.items():
            with self.subTest(nome):
                pasta = self.preparar()
                self.gravar_lote(pasta, "lote-000.json", [conversa])
                with self.assertRaises(ErroDeExecucao):
                    situacao(pasta)
                shutil.rmtree(pasta)

    def planilha(self, conversas, alvo=100):
        pasta = self.preparar(alvo=alvo)
        self.gravar_lote(pasta, "lote-000.json", conversas)
        arquivo, resumo = gerar_planilha(pasta, destino=self.saida)
        livro = load_workbook(arquivo)
        abas = {}
        for nome in ("Execuções", "Fila de revisão"):
            linhas = list(livro[nome].iter_rows(values_only=True))
            abas[nome] = [dict(zip(linhas[0], l)) for l in linhas[1:]]
        return arquivo, resumo, livro, abas

    def test_planilha_tem_uma_linha_por_conversa_sinalizada_ate_o_alvo(self):
        arquivo, resumo, livro, abas = self.planilha(
            [
                self.conversa(2, True, ("Não", "Sim", "Sim"), veredito="Sem cobertura"),
                self.conversa(0, True),
                self.conversa(1, False),
                self.conversa(3, True, ("Sim", "Sim", "Não")),
            ],
            alvo=2,
        )
        self.assertEqual(arquivo.name, "m-2026-12-04-1030.xlsx")
        cabecalho = [c.value for c in livro["Execuções"][1]]
        for coluna in ("ID da Conversa", "Link", "Data da Execução", "Versão da configuração",
                       "Nota", "Aprovada", "Veredito", "Justificativa do Veredito",
                       "Artigos de referência", "Contradição", "Trechos da Contradição",
                       "A: opção", "A: justificativa", "C: justificativa"):
            self.assertIn(coluna, cabecalho)
        linhas = abas["Execuções"]
        self.assertEqual(len(linhas), 2)  # alvo de 2; a posição 3 fica de fora
        primeira, segunda = linhas
        self.assertEqual(primeira["ID da Conversa"], "215000000000000")
        self.assertAlmostEqual(primeira["Nota"], 0.9)  # (8500 + 100×50) / 150
        self.assertEqual(primeira["Aprovada"], "Sim")
        self.assertEqual(primeira["Veredito"], "Correta")
        self.assertIn("Artigo X (editado em 2026-11-10): https://", primeira["Artigos de referência"])
        self.assertEqual(primeira["Contradição"], "Não")
        self.assertEqual(primeira["Data da Execução"], "04/12/2026 10:30")
        self.assertEqual(primeira["Versão da configuração"], "não versionada")
        self.assertEqual(primeira["B: opção"], "Parcial")
        self.assertEqual(segunda["ID da Conversa"], "215000000000002")
        self.assertAlmostEqual(segunda["Nota"], 0.4)  # Sem cobertura fica fora: (0×60 + 100×30 + 100×10) / 100
        self.assertEqual(segunda["Veredito"], "Sem cobertura")
        self.assertEqual(resumo["julgadas"], 4)
        self.assertEqual(resumo["sinalizadas_na_planilha"], 2)

    def test_contradicao_vira_incorreta_com_nota_zero(self):
        _, resumo, _, abas = self.planilha([self.conversa(0, True, contradicao=True, tipo="fin_e_humano")])
        linha = abas["Execuções"][0]
        self.assertEqual(linha["Veredito"], "Incorreta")
        self.assertEqual(linha["Nota"], 0)
        self.assertEqual(linha["Contradição"], "Sim")
        self.assertEqual(linha["Trechos da Contradição"], "Fin: A. Humano: B.")
        self.assertTrue(linha["Justificativa do Veredito"].startswith("Incorreta por Contradição. Pela Central de Ajuda, seria Correta"))
        self.assertEqual(resumo["contradicoes"], 1)

    def test_fila_de_revisao_so_com_parcial_e_incorreta(self):
        _, resumo, livro, abas = self.planilha([
            self.conversa(0, True, veredito="Correta"),
            self.conversa(1, True, veredito="Parcialmente correta"),
            self.conversa(2, True, veredito="Incorreta"),
            self.conversa(3, True, veredito="Sem cobertura"),
            self.conversa(4, True, contradicao=True, tipo="fin_e_humano"),
        ])
        fila = abas["Fila de revisão"]
        self.assertEqual([l["ID da Conversa"][-1] for l in fila], ["1", "2", "4"])
        self.assertEqual({l["Veredito"] for l in fila}, {"Parcialmente correta", "Incorreta"})
        for coluna in ("Veredito revisado", "Causa", "Revisor"):
            self.assertIn(coluna, fila[0])
        self.assertEqual(resumo["fila_de_revisao"], 3)
        listas = {v.formula1: str(v.sqref) for v in livro["Fila de revisão"].data_validations.dataValidation}
        self.assertEqual(
            listas['"Artigo desatualizado,Artigo faltando,Fin interpretou mal o artigo,'
                   'Humano contradisse o Fin,Verificação errou,Outro"'],
            "K2:K4",
        )
        self.assertEqual(listas['"Correta,Parcialmente correta,Incorreta,Sem cobertura"'], "J2:J4")

    def test_fila_de_revisao_sem_limite(self):
        conversas = [self.conversa(i, True, veredito="Incorreta") for i in range(1200)]
        _, resumo, livro, abas = self.planilha(conversas, alvo=1200)
        self.assertEqual(len(abas["Fila de revisão"]), 1200)
        self.assertEqual(resumo["fila_de_revisao"], 1200)
        faixas = {str(v.sqref) for v in livro["Fila de revisão"].data_validations.dataValidation}
        self.assertEqual(faixas, {"J2:J1201", "K2:K1201"})


class TestTeste(unittest.TestCase):
    """Skill testar-monitor: roda o Monitor sem gerar arquivo."""

    # mesmos ajudantes da TestExecucao, sem herdar os testes dela
    setUp = TestExecucao.setUp
    tearDown = TestExecucao.tearDown
    preparar = TestExecucao.preparar
    conversa = staticmethod(TestExecucao.conversa)
    gravar_lote = TestExecucao.gravar_lote

    def preparar_teste(self, ids=None):
        return preparar(self.monitor, destino=self.saida, agora=self.agora, raiz=self.repo.raiz,
                        modo="ids" if ids else "amostra", ids=ids)

    def test_amostra_mostra_10_sinalizadas_e_5_nao(self):
        pasta = self.preparar_teste()
        self.assertEqual(pasta.name, "teste-m-2026-12-04-1030")
        self.gravar_lote(pasta, "lote-000.json", [self.conversa(i, i % 2 == 0) for i in range(30)])
        resultado = resultado_do_teste(pasta)
        mostradas = resultado["conversas"]
        self.assertEqual(sum(1 for c in mostradas if c["sinalizada"]), 10)
        self.assertEqual(sum(1 for c in mostradas if not c["sinalizada"]), 5)
        self.assertEqual(resultado["julgadas"], 30)
        sinalizada = next(c for c in mostradas if c["sinalizada"])
        for campo in ("nota", "veredito", "artigos", "criterios", "por_que"):
            self.assertIn(campo, sinalizada)
        self.assertEqual([c["criterio"] for c in sinalizada["criterios"]], ["A", "B", "C"])
        self.assertNotIn("veredito", next(c for c in mostradas if not c["sinalizada"]))

    def test_amostra_para_com_10_sinalizadas(self):
        pasta = self.preparar_teste()
        self.gravar_lote(pasta, "lote-000.json", [self.conversa(i, True) for i in range(10)])
        self.assertEqual(situacao(pasta)["faltam"], 0)

    def test_ids_julga_todas_e_lista_as_nao_encontradas(self):
        ids = [str(215000000000000 + i) for i in (0, 1, 7)]
        pasta = self.preparar_teste(ids=ids)
        conversas = [self.conversa(0, True), self.conversa(1, False)]
        conversas[1]["passa_filtros"] = False
        self.gravar_lote(pasta, "lote-000.json", conversas[:1])
        self.assertEqual(situacao(pasta)["faltam"], 2)
        registrar_dados = json.loads((pasta / "execucao.json").read_text(encoding="utf-8"))
        registrar_dados["candidatas"] = 2
        (pasta / "execucao.json").write_text(json.dumps(registrar_dados), encoding="utf-8")
        self.assertEqual(situacao(pasta)["faltam"], 1)
        self.gravar_lote(pasta, "lote-001.json", conversas[1:])
        self.assertEqual(situacao(pasta)["faltam"], 0)
        resultado = resultado_do_teste(pasta)
        self.assertEqual(len(resultado["conversas"]), 2)
        self.assertFalse(resultado["conversas"][1]["passa_filtros"])
        self.assertEqual(resultado["nao_encontradas"], [ids[2]])

    def test_teste_aceita_monitor_arquivado(self):
        self.repo.escrever("monitores/m.md", MONITOR.replace("status: ativo", "status: arquivado"))
        self.assertTrue(self.preparar_teste().exists())

    def test_teste_nao_gera_planilha_e_e_descartado(self):
        pasta = self.preparar_teste()
        self.gravar_lote(pasta, "lote-000.json", [self.conversa(0, True)])
        with self.assertRaises(ErroDeExecucao):
            gerar_planilha(pasta, destino=self.saida)
        descartar_teste(pasta)
        self.assertFalse(pasta.exists())
        self.assertEqual(list(self.saida.glob("*.xlsx")), [])

    def test_descartar_recusa_pasta_de_execucao(self):
        pasta = self.preparar()
        with self.assertRaises(ErroDeExecucao):
            descartar_teste(pasta)
        self.assertTrue(pasta.exists())


class TestCentral(unittest.TestCase):
    def test_html_para_texto(self):
        html = "<zd-summary-block><p>Resumo&nbsp;aqui.</p></zd-summary-block><h3>Passos</h3><ol><li>Abra</li><li>Clique</li></ol>"
        self.assertEqual(html_para_texto(html), "Resumo aqui.\n\nPassos\n\n- Abra\n\n- Clique")

    def test_buscar_monta_a_consulta_e_ignora_rascunhos(self):
        chamadas = []

        def falso(url):
            chamadas.append(url)
            return {"results": [
                {"id": 1, "title": "T1", "html_url": "u1", "edited_at": "2026-11-10T19:16:27Z", "snippet": "<em>x</em> y"},
                {"id": 2, "title": "T2", "html_url": "u2", "draft": True},
            ]}

        resultado = buscar("lançamento não aparece", 2, baixar=falso)
        self.assertIn("locale=pt-br", chamadas[0])
        self.assertIn("query=lan%C3%A7amento", chamadas[0])
        self.assertEqual(resultado, [{"id": 1, "titulo": "T1", "link": "u1", "editado_em": "2026-11-10", "trecho": "x y"}])


class TestGitignore(unittest.TestCase):
    def test_planilha_e_execucoes_fora_do_git(self):
        regras = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("*.xlsx", regras)
        self.assertIn(".execucoes/", regras)


if __name__ == "__main__":
    unittest.main()
