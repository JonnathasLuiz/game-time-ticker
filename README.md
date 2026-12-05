# GameTimeTicker
A smart, Python-based time ticker for game apps.

## About the goals
The main goal with it is to **learn**, focusing on these main topics:
- Best practices in Python programming.
- Maintaining it with minimal external dependencies.
- Maintaining backward compatibility.
- Maintaining tests covering most of the code. 

**Join our discussion and help us improve.**

## 🚀 Como configurar e rodar o projeto localmente

Siga os passos abaixo após clonar o repositório para preparar o ambiente e executar os testes.

### 1. Clonar o repositório
```bash
git clone <URL_DO_SEU_REPOSITORIO>
cd game-time-ticker
```

### 2. Criar e ativar um ambiente virtual (Recomendado)
Isola as dependências do projeto para evitar conflitos com outros pacotes do sistema.

**No Linux / macOS / Termux:**
```bash
python -m venv .venv
source .venv/bin/activate
```

**No Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Instalar o projeto e dependências de desenvolvimento
Como o projeto utiliza a estrutura `src/`, é necessário instalá-lo em modo editável (`-e`) junto com os pacotes de teste (`[dev]`):

```bash
pip install -e ".[dev]"
```

> **Nota para Termux (Android):** Caso já tenha o `pytest` e o `pytest-asyncio` instalados globalmente e queira evitar recompilar pacotes, rode apenas:
> ```bash
> pip install --no-build-isolation --no-deps -e .
> ```

### 4. Rodar os testes
Com o ambiente configurado, execute a suíte de testes com:

```bash
python -m pytest
```

Para rodar um arquivo de teste específico:
```bash
python -m pytest tests/test_tick_hooks.py
```
