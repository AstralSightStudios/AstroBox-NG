import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/postcss";
import presetEnv from "postcss-preset-env";

import appLayer from "./scripts/postcss-app-layer.mjs";

export default {
  plugins: [
    // Tailwind v4 的自动内容扫描默认以 process.cwd() 为根目录；从仓库根运行构建时
    // 会把 src-tauri（含几十 GB 的 target）当成源码目录扫描，导致构建长时间卡死。
    // 这里限定为前端源码目录，@source 指令仍以 tailwind.css 为基准正常工作。
    tailwindcss({
      config: "./tailwind.config.cjs",
      base: fileURLToPath(new URL("./web/src", import.meta.url)),
    }),
    // cascade-layers 的 polyfill 只按单文件模拟层序，看不见项目自己的 CSS，
    // 结果把层叠顺序拧成了「项目 CSS 恒定垫底」，代价还是 1.1 MB 产物和
    // 11 万个 :not(#\#) 选择器。这里关掉它改用原生 @layer，配合下面的
    // appLayer 还原原有顺序。只关这一个特性——浏览器目标（也就是 SWC 与
    // core-js 的目标）一律不动。
    presetEnv({ features: { "cascade-layers": false } }),
    appLayer(),
  ],
};
