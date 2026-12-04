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
from ferramentas.consulta import montar_consulta
from ferramentas.execucao import ErroDeExecucao, gerar_planilha, preparar, situacao
from ferramentas.nota import calcular_nota

SCORECARD = """\
---
nome: Exemplo
limite_aprovacao: 80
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
        resultado = calcular_nota(self.scorecard, {"A": "Sim", "B": "Parcial", "C": "Sim"})
        self.assertAlmostEqual(resultado.nota, 85.0)
        self.assertTrue(resultado.aprovada)

    def test_critico_reprovado_zera(self):
        resultado = calcular_nota(self.scorecard, {"A": "Sim", "B": "Sim", "C": "Não"})
        self.assertEqual(resultado.nota, 0.0)
        self.assertFalse(resultado.aprovada)
        self.assertEqual(resultado.zerada_por, "C")

    def test_nao_pontuado_fica_fora_da_conta(self):
        # (0×60 + 100×10) / 70 = 14,3%
        resultado = calcular_nota(self.scorecard, {"A": "Não", "B": "Não se aplica", "C": "Sim"})
        self.assertAlmostEqual(resultado.nota, 1000 / 70)
        self.assertFalse(resultado.aprovada)

    def test_limite_de_aprovacao_e_inclusivo(self):
        texto = SCORECARD.replace("limite_aprovacao: 80", "limite_aprovacao: 85")
        scorecard = carregar_scorecard(self.repo.escrever("scorecards/outro.md", texto))
        resultado = calcular_nota(scorecard, {"A": "Sim", "B": "Parcial", "C": "Sim"})
        self.assertTrue(resultado.aprovada)

    def test_opcao_inexistente_e_recusada(self):
        with self.assertRaises(ValueError):
            calcular_nota(self.scorecard, {"A": "Talvez", "B": "Sim", "C": "Sim"})

    def test_criterio_faltando_e_recusado(self):
        with self.assertRaises(ValueError):
            calcular_nota(self.scorecard, {"A": "Sim", "B": "Sim"})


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
    def conversa(posicao, sinalizada, opcoes=("Sim", "Parcial", "Sim")):
        conversa = {
            "posicao": posicao,
            "intercom_conversation_id": str(215000000000000 + posicao),
            "link": f"https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/{215000000000000 + posicao}",
            "tipo_conversa": "so_fin",
            "sinalizada": sinalizada,
            "justificativa_sinalizacao": "motivo",
            "criterios": [],
        }
        if sinalizada:
            conversa["criterios"] = [
                {"criterio": nome, "opcao": opcao, "justificativa": f"porque {nome}"}
                for nome, opcao in zip("ABC", opcoes)
            ]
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

    def test_planilha_tem_uma_linha_por_conversa_sinalizada_ate_o_alvo(self):
        pasta = self.preparar(alvo=2)
        self.gravar_lote(
            pasta,
            "lote-000.json",
            [
                self.conversa(2, True, ("Não", "Sim", "Sim")),
                self.conversa(0, True),
                self.conversa(1, False),
                self.conversa(3, True, ("Sim", "Sim", "Não")),
            ],
        )
        arquivo, resumo = gerar_planilha(pasta, destino=self.saida)
        self.assertEqual(arquivo.name, "m-2026-12-04-1030.xlsx")
        aba = load_workbook(arquivo)["Execuções"]
        linhas = list(aba.iter_rows(values_only=True))
        cabecalho = linhas[0]
        for coluna in ("ID da Conversa", "Link", "Data da Execução", "Versão da configuração",
                       "Nota", "Aprovada", "A: opção", "A: justificativa", "C: justificativa"):
            self.assertIn(coluna, cabecalho)
        self.assertEqual(len(linhas), 3)  # cabeçalho + alvo de 2; a posição 3 fica de fora
        primeira = dict(zip(cabecalho, linhas[1]))
        self.assertEqual(primeira["ID da Conversa"], "215000000000000")
        self.assertAlmostEqual(primeira["Nota"], 0.85)
        self.assertEqual(primeira["Aprovada"], "Sim")
        self.assertEqual(primeira["Data da Execução"], "04/12/2026 10:30")
        self.assertEqual(primeira["Versão da configuração"], "não versionada")
        self.assertEqual(primeira["B: opção"], "Parcial")
        segunda = dict(zip(cabecalho, linhas[2]))
        self.assertEqual(segunda["ID da Conversa"], "215000000000002")
        self.assertAlmostEqual(segunda["Nota"], 0.4)  # (0×60 + 100×30 + 100×10) / 100
        self.assertEqual(segunda["Aprovada"], "Não")
        self.assertEqual(resumo["julgadas"], 4)
        self.assertEqual(resumo["sinalizadas_na_planilha"], 2)


class TestGitignore(unittest.TestCase):
    def test_planilha_e_execucoes_fora_do_git(self):
        regras = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("*.xlsx", regras)
        self.assertIn(".execucoes/", regras)


if __name__ == "__main__":
    unittest.main()
