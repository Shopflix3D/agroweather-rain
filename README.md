# agroweather-rain

Gera, a cada ciclo do modelo NOAA GFS (00/06/12/18 UTC), 24 quadros de previsão de
chuva (+3 h a +72 h) em PNG Web Mercator e publica no GitHub Pages. O app AgroWeather Live
lê `manifest.json` e anima os quadros na camada "Modelo" do mapa.

- Dados: NOAA GFS 0,25° (NOAA/NWS, EUA) — trabalho do governo federal dos EUA, domínio
  público, uso comercial permitido. Fonte: bucket aberto `noaa-gfs-bdp-pds` (AWS Open Data).
- Atribuição exibida no app: "NOAA GFS".
- Ativar uma vez: Settings → Pages → Source: **GitHub Actions**.
