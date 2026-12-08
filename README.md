# Claude Code Launcher · Night Signal

Yerel **Ollama** modellerini tek tıkla **Claude Code**'a bağlayan Windows masaüstü arayüzü.
Arayüz dili: *gece · sinyal · kanıt* (Night Signal).

## Özellikler

- **Model listesi** — `ollama` üzerindeki kurulu modelleri listeler (`/api/tags`)
- **Canlı durum** — modelin gerçekten bellekte çalışıp çalışmadığını `api/ps` üzerinden gösterir
- **Durdur** — seçili/yüklü modeli bellekten düşürür (`ollama stop`)
- **Force Stop** — onaylı şekilde tüm modelleri boşaltıp Ollama servisini kapatır
- **Claude Code Başlat** — `ANTHROPIC_BASE_URL` ve model değişkenlerini ayarlayıp Claude Code'u yeni pencerede açar
- **LiteLLM Proxy** — yapılandırma dosyasıyla ayrı pencerede LiteLLM başlatır
- **Komut kutusu** — üretilen PowerShell komutunu gösterir, kopyalar
- **.bat dışa aktarım** — masaüstüne tek tıkla çalıştırılabilir başlatıcı yazar
- **Night Signal teması** — yıldız alanı, sinyal ağı, dönen kaşe ve hayalet maskot

## Gereksinimler

- Windows 10/11
- Python 3.10+
- [Ollama](https://ollama.com) (yerel model sunucusu)
- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) CLI (`npm i -g @anthropic-ai/claude-code`)
- İsteğe bağlı: `litellm` (LiteLLM Proxy butonu için)

## Kurulum

```bash
pip install -r requirements.txt
python claude_launcher.py
```

Model indirip sunucuyu başlatın:

```bash
ollama pull qwen3.5:9b
ollama serve
```

## Kullanım

1. Uygulamayı açın, listeden bir model seçin.
2. **Claude Code Başlat · Launch** ile Claude Code yeni bir PowerShell penceresinde açılır.
3. Modeli bellekten boşaltmak için **Durdur**, Ollama'yı tamamen kapatmak için **Force Stop** kullanın.

Launcher, Claude Code'a şu ortam değişkenlerini verir:

```
ANTHROPIC_AUTH_TOKEN=ollama
ANTHROPIC_BASE_URL=http://localhost:11434
ANTHROPIC_API_KEY=
```

## Derleme (exe)

```bash
pip install pyinstaller
pyinstaller claude_launcher.spec
```

Çıktı: `dist/claude_launcher.exe`

## Proje yapısı

```
claude_launcher.py    # tüm arayüz ve başlatma mantığı (tek dosya)
claude_launcher.spec  # PyInstaller yapılandırması
litellm_config.yaml   # LiteLLM proxy ayarları
claudecode-color .ico # uygulama ikonu
```
