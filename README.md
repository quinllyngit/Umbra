# Umbra

Quadro investigativo e bloco de notas em overlay para Windows, abertos a qualquer momento com `Ctrl + Alt + \`.

## Versões

| Versão | O que é | Download |
|---|---|---|
| **Umbra** | Quadro com post-its, imagens, fios e riscos | `Umbra.zip` |
| **Umbra Lite** | Bloco de notas compacto com abas | `Umbra_Lite.zip` |

## Instalação

1. Baixe o `.zip` da versão desejada na página de **Releases**.
2. Extraia em uma pasta própria, fora de "Arquivos de Programas".
3. Execute o `.exe`.

Na primeira abertura, o Windows pode exibir "O Windows protegeu o computador", porque o programa não tem assinatura digital. Clique em **Mais informações** → **Executar assim mesmo**. As duas versões usam o mesmo atalho, então abra uma de cada vez.

## Umbra

| Ação | Controle |
|---|---|
| Mostrar ou esconder | `Ctrl + Alt + \` |
| Editar | Duplo clique |
| Novo post-it | `N` |
| Adicionar imagem | `I`, arrastar ou `Ctrl + V` |
| Mover | `A` |
| Apagar selecionado | `Del` ou `Backspace` |
| Conectar com fio | `C` |
| Cortar fios | `Shift` + arrastar |
| Riscar | `D` (`1` a `4` mudam a cor) |
| Borracha | `B` (`Shift` + rolagem muda o tamanho) |
| Mover a tela | Botão direito no vazio |
| Zoom | Rolagem |
| Painel de quadros | `Tab` |
| Ajuda | `H` |

Os quadros ficam na pasta `boards`, ao lado do executável.

## Umbra Lite

- Abas numeradas: `+` cria, botão direito na aba **apaga a aba e o texto, sem confirmação**.
- Salvamento automático.
- **Fixar** mantém a janela aberta ao clicar fora.
- `Esc` esconde e **Sair** encerra.
- Janela móvel pelo topo e redimensionável pelo canto.

As notas ficam na pasta `notes`, ao lado do executável.

## Executando pelo código-fonte

Requer Windows e Python. Entre em `normal` ou `lite`:

```powershell
pip install -r requirements.txt
python main.py
```

Para gerar o executável (em `dist/`):

```powershell
pip install pyinstaller
pyinstaller Umbra.spec
```
