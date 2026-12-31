# 從原始碼建置

需要 Ubuntu 24.04（WSL 也可以）、自己的三片光碟，以及約 20 GB 空間。

1. 取得原始碼：

   ```sh
   git clone -b zh-tw https://github.com/lming888/sotn-ultimate-zhTW
   cd sotn-ultimate-zhTW
   ```

2. 裝工具。清單在上游的 [Building from source](../../mods/sotn-ultimate/README.md#building-from-source)：sotn-decomp 的工具鏈、Go、Rust、Node 22 以上。解光碟還要 `bchunk` 和 `7z`。

3. 把三片光碟的映像解到 `disks/`。先放好這四個檔：

   - `disks/sotn.us.bin`：PS1 美版 Track 1
   - `disks/sotn.us.cue`：

     ```
     FILE "sotn.us.bin" BINARY
       TRACK 01 MODE2/2352
         INDEX 01 00:00:00
     ```

   - `disks/sotn.saturn.bin`：Saturn 日版 Track 1
   - `disks/sotn.saturn.cue`：

     ```
     FILE "sotn.saturn.bin" BINARY
       TRACK 01 MODE1/2352
         INDEX 01 00:00:00
     ```

   然後執行：

   ```sh
   make extract_disk_us
   make disks/saturn VERSION=saturn
   bash mods/sotn-ultimate/tools/extract_psp.sh PSP美版.iso
   ```

   解 Saturn 那一步，最後會顯示 `Error 2 (ignored)`，這是正常的。`disks/saturn` 裡應有 291 個項目。

4. 第一次建置：

   ```sh
   MOD_ZHTW=1 bash mods/sotn-ultimate/tools/build_fresh.sh
   ```

   這支腳本會補齊子模組、Python 環境和各種先決產物，再執行 `build_disc.sh`。
5. 之後改了東西，或第一次的 MD5 不對，用這個再建一次：

   ```sh
   source .venv/bin/activate
   MOD_ZHTW=1 bash mods/sotn-ultimate/tools/build_disc.sh
   ```

成品是 `build/sotn_ultimate.bin`，MD5 應為 `02ba76843635b80dc67780b3ea1e5581`。不設 `MOD_ZHTW` 就建出上游的英文版 v1.5，MD5 為 `bff57a70f92e84b0812b57a85450c35c`。

標題畫面的插圖和標誌、讀取畫面的標誌、PSP 版瑪莉亞狀態列的底圖不在這個 repo 裡，建置時從 `disks/` 取。

## 中文化放在哪裡

| 位置 | 內容 |
|---|---|
| `mods/sotn-ultimate/zhtw/strings` | 譯文，一行一句。原文不在裡面，只有代號 |
| `mods/sotn-ultimate/zhtw/glossary.tsv` | 譯名表 |
| `mods/sotn-ultimate/zhtw/font` | 字型與授權 |
| `mods/sotn-ultimate/zhtw/art` | GAME OVER 的字樣圖、蓋住英文引言的複製規則、標題畫面的合成規則（後兩項只有數字和我們的字，沒有圖） |
| `mods/sotn-ultimate/zhtw/player` | 玩家用的工具 |
| `mods/sotn-ultimate/src/zhtw` | 畫中文字的程式 |
| `mods/sotn-ultimate/tools/build_zhtw.py`、`zh*.py` | 建置時把譯文、字型和圖放進遊戲的工具 |

程式的改動都在 `MOD_ZHTW` 開關裡。出招的簡易按法在 `mods/sotn-ultimate/src/commands/simple_cmd.h`，由 `MOD_EASY_CMD` 控制，開了 `MOD_ZHTW` 就會一起開（`mods/sotn-ultimate/include/game_mod.h`）。

## 做補丁

先建好中文版，再執行：

```sh
.venv/bin/python mods/sotn-ultimate/tools/zh_make_patch.py 英文版v1.5.bin build/sotn_ultimate.bin \
    disks/sotn.saturn.bin PSP美版.iso SOTN_Ultimate_zhTW_V1.0.dat
```

需要 `xdelta3`，只用來找出兩片的差異。玩家用的工具在 `mods/sotn-ultimate/zhtw/player`。成品的大小和 SHA-256 寫在那兩支工具裡，成品變了，兩支都要跟著改（數值在 `zh_make_patch.py` 的輸出裡）。

GAME OVER 畫面的英文引言，用同一張圖上別處的沙地蓋住。`gameover_sand.json` 記的是「第幾列、第幾點、幾點、從哪一列、哪一點」，圖本身從光碟來；做補丁時這些點也寫成從玩家的光碟複製。

標題畫面由三處程式合成：建置用的 `zh_title_art.py`，和玩家用的兩支工具。三處都只用整數運算，結果必須完全相同，改一處就要改三處。中文字和署名改了之後，用 `zh_title_cover.py --text` 重新排字。

PSP 版瑪莉亞的狀態列也是這樣：圖在光碟裡是壓縮的，補丁只帶「瑪莉亞」三個字的圖案和位置，玩家的工具從 PSP 光碟取出原圖、解開、換上名字、再壓回去。壓縮的步驟在 `zh_mar2_hud.py` 的 `deflate` 和兩支工具裡，三處的結果必須和建置時 `bin/sotn-assets` 壓出來的完全相同，`zh_make_patch.py` 會核對。
