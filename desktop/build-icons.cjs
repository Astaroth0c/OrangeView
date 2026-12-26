const fs = require("fs");
const path = require("path");
const sharp = require("sharp");
const pngToIco = require("png-to-ico");

(async () => {
  const assets = path.join(__dirname, "assets");
  const svg = path.join(assets, "orangeview.svg");
  const png = path.join(assets, "orangeview.png");
  const ico = path.join(assets, "orangeview.ico");
  await sharp(svg).resize(512, 512).png().toFile(png);
  await fs.promises.writeFile(ico, await pngToIco(png));
  console.log("Ícones OrangeView gerados: PNG e ICO.");
})().catch((error) => {
  console.error("Falha ao gerar ícones OrangeView:", error);
  process.exit(1);
});
