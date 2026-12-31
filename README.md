# SOTN Ultimate 繁體中文版

PS1《惡魔城 月下夜想曲》改版 **SOTN Ultimate** 的台灣繁體中文化。目前版本 **V1.0**（2026-12-31），以上游 SOTN Ultimate **v1.5** 為底。

**只相容英文版 SOTN Ultimate v1.5。上游最新的 v1.6 不能用，下載製作工具時請選 v1.5。**

**除了中文化，這一版也改了出招按法和劇情略過規則，而且不能關掉。** 開始玩之前請先看[除了中文化還改了什麼](#除了中文化還改了什麼)。

（[English summary below](#english)）

SOTN Ultimate 是 Renan Bianchi 的作品，把 Sega Saturn 版獨有的關卡、敵人、道具、音樂和瑪莉亞，以及 PSP 版的配音、劇本和瑪莉亞，全部放進 PS1 的一片光碟。這個專案是它的分支，經作者同意製作，在上面加了繁體中文，也改了部分操作。原作請看 [renanbianchi/sotn-ultimate](https://github.com/renanbianchi/sotn-ultimate)。

![標題畫面](docs/media/zh-tw-title.png)

| 主選單 | 選擇角色 | 里希特的招式表 |
|---|---|---|
| ![主選單](docs/media/zh-tw-menu.png) | ![選擇角色](docs/media/zh-tw-player-select.png) | ![里希特的招式表](docs/media/zh-tw-moves.png) |

## 下載與安裝

**要準備的是 3 片原版光碟，最後得到 1 個中文版 .bin。** 分兩步做：

| 步驟 | 放進去的檔 | 用什麼做 | 得到 |
|---|---|---|---|
| 第一步：英文版 | 3 個：PS1 美版、Saturn 日版、PSP 美版 | 上游的網頁 `builder.html` | 1 個：英文版 v1.5 的 .bin |
| 第二步：中文版 | 3 個：英文版、Saturn 日版、PSP 美版，再加這裡下載的 7 個附件 | 執行一次 `zhtw_patch` | 1 個：`SOTN_Ultimate_zhTW_V1.0.bin` |

第二步不用再放 PS1 美版，它已經在英文版裡了；還要 Saturn 和 PSP，是因為標題畫面的圖由工具從你自己的光碟取。

三片都要是你自己的原版光碟，和上游 Ultimate 的要求一樣，缺一片都做不出來。補丁裡沒有從光碟取出的程式、圖和音樂，標題插圖和標誌這些圖由工具從你自己的光碟取。補丁自帶的圖列在[授權](#授權)那一節。

1. **第一步：做英文版。** 這一步放 3 個檔。用上游 [v1.5 的 builder.html](https://github.com/renanbianchi/sotn-ultimate/releases/tag/v1.5) 和下面三片光碟映像，做出英文版 Ultimate v1.5。要選 v1.5，不是最新版。

   | 光碟 | 映像 | MD5 |
   |---|---|---|
   | 月下夜想曲 PS1 美版（SLUS-00067） | Track 1 的 .bin | `acbb3a2e4a8f865f363dc06df147afa2` |
   | 月下夜想曲 Saturn 日版（T-9527G，v1.400） | Track 1 的 .bin | `32f037579707e192320db6e8f24ef571` |
   | Castlevania: The Dracula X Chronicles PSP 美版（ULUS-10277） | .iso | `9734bc89f4956324c28df897e25f1a71` |

2. **第二步：放進同一個資料夾。** 到 [Releases](https://github.com/lming888/sotn-ultimate-zhTW/releases/tag/zh-tw-v1.0) 下載全部 7 個附件，和這 3 個檔放在一起，這 3 個檔的檔名不限：剛做好的英文版 .bin、Saturn 映像、PSP 映像。
3. **第二步：執行一次工具。**
   - Windows：先解除封鎖，再雙擊 `zhtw_patch.bat`。解除的方法：在 `zhtw_patch.bat` 上按右鍵 →「內容」→ 勾「解除封鎖」→「確定」，`zhtw_patch.ps1` 也做一次
   - macOS、Linux：在那個資料夾打開終端機，輸入 `perl zhtw_patch.pl`

   工具會認出每個檔是哪一片，做出成品並核對。拿錯片時會直接說那是哪一片、還缺哪一片。
4. **玩。** 用模擬器開 `SOTN_Ultimate_zhTW_V1.0.cue`。

成品 716,263,968 位元組，MD5 `02ba76843635b80dc67780b3ea1e5581`，SHA-256 `ab601718f17860311f39a8b24e4d6b77cbf596e4cebddddbd421743a66b37619`。每個人做出來都一樣。詳細步驟與常見錯誤在 `README_zhTW.txt`。

## 中文化的範圍

已中文化：

- 劇情對話。日文、PSP 英文、PS1 英文三種配音，各有自己的中文字幕
- 標題、選單、選角色畫面、各角色的設定與按鍵畫面、存檔畫面
- 道具、裝備、遺物、招式的名稱與說明，敵人圖鑑
- 進入區域時的大字地名、GAME OVER 畫面

維持原文：

- 標誌、PRESS START BUTTON、HP／MP／STR 這類縮寫
- 製作名單的職稱與人名。名單一行都沒有刪，只加了三行繁體中文化署名
- 部分曲名，以及語音本身（沒有中文配音）

## 除了中文化還改了什麼

**這一版也改了操作和幾項玩法設定，沒有開關可以關掉。** 想要原本的搓招按法，請玩上游的英文版。影響玩法的改動都列在下面。

### 出招改成簡易按法

原版的搓招指令全部拿掉，換成單鍵，或「同一個方向快速按兩下，再按一個鍵」。按法以預設按鍵為準，改過按鍵設定就跟著變。消耗的魔力和愛心與上游相同。

**里希特**

| 招式 | 上游 v1.5 | 這一版 |
|---|---|---|
| 襲爪雷斬 | ↑↓↘＋□ | ○（地面） |
| 衝天 | ↓↑＋× | R1（地面、空中下落時） |
| 熾炎鞭 | 沒帶副武器時按 △ | L1（地面，帶著副武器也能用，愛心 15） |

**瑪莉亞（Saturn 版）**

| 招式 | 上游 v1.5 | 這一版 |
|---|---|---|
| 雷韌拳 | ↓↘→＋□／○ | L1（地面，魔力 40） |
| 昇龍拳 | ↓↑＋× | R1（地面、空中下落時，魔力 4） |
| 玄龜護體 | ←↖↑↗→＋□／○ | ↑↑＋□（地面，魔力 80） |
| 猛虎突襲 | ↑↓↘→＋□／○ | ↓↓＋□（地面，魔力 100） |
| 喚龍騰空 | ←→↘↓↙←→＋□／○ | ↑↑＋×（地面，魔力 120） |
| 喚鳳翔擊 | ↑（按住）↗→↘↓＋□／○ | ↓↓＋×（地面，魔力 60） |
| 四象神光擊 | ↑↗→↘↓↙←↖↑（按住）↓＋□／○ | ↑↑＋○（地面，魔力 150） |

**瑪莉亞（PSP 版）**

| 招式 | 上游 v1.5 | 這一版 |
|---|---|---|
| 流光旋衝 | ↑↓↘＋□ | R2（地面，往面向的方向） |
| 昇龍拳 | ↓↑＋× | L2（地面） |

**阿魯卡多**

| 招式 | 上游 v1.5 | 這一版 |
|---|---|---|
| 暗黑變身 | 原版搓招 | ↓↓＋×（地面） |
| 喚魂彈 | 原版搓招 | ↓↓＋○（地面） |
| 紅蓮業火 | 原版搓招 | ↓↓＋□（地面） |
| 四靈召喚 | 原版搓招 | ↑↑＋×（地面） |
| 奪魂禁術 | 原版搓招 | ↑↑＋□（地面） |
| 邪王百劍煉獄殺 | 原版搓招 | ↑↑＋○（地面，要帶著魔劍） |
| 疾狼突襲 | 狼形態搓招＋□ | 狼形態按 ○（要有「狼魂奧義」），□ 只剩咬擊 |
| 魔翼破空 | 蝙蝠形態按住 × 搓招 | 蝙蝠形態飛行中按 × |
| 反重力靴 | ↓↑＋× | 按住 ↑ 再按 △，地面、跳起、下落都能用 |

- R1、L1 可以中斷前一招。里希特在襲爪雷斬途中按 R1，直接接衝天。瑪莉亞（Saturn 版）站著或蹲著踢擊時按 R1，直接接昇龍拳；射擊的姿勢還沒收完時按 L1，直接接雷韌拳，射出去的那一發照樣飛。上游都要等前一招結束。
- 能出招的姿勢放寬了。里希特和瑪莉亞跑步時也能直接出招；阿魯卡多的六招，站、走、蹲、跑都能出。上游有些招不能在跑步或蹲下時出。
- 襲爪雷斬，以及 PSP 版瑪莉亞的流光旋衝和昇龍拳，這一版只能在地面出。上游在空中也能出。
- 魔翼破空途中不能再接一次，要等它結束。上游可以接。
- 其他動作沒有改：副武器、△ 必殺技、衝刺、滑行、空中踢、武器的特殊攻擊，都照上游。
- 反重力靴不必先用過二段跳，空中也可以連續出，每次扣魔力。原版要先二段跳才能在空中出。
- 招式表與按鍵設定跟著改。里希特和兩個瑪莉亞的按鍵設定多了這些招式和「復位預設鍵」，把一招換到別的鍵時，兩招互換。阿魯卡多的魔法頁一開始就列出全部八招，不必先學會。

### 其他設定

- **略過劇情。** 上游從新遊戲就能按 START 略過所有劇情。這一版改回原版規則：每段劇情第一次要看完，看過一次或破關之後才能略過。序章捲動文字第一次就能略過。上游的存檔已經記成全部看過，讀進來照樣能略過。
- **預設配音是日文。** 上游預設 PSP 英文配音。新遊戲在選角色畫面可以改。
- **魔劍使魔。** 剛換上魔劍就放邪王百劍煉獄殺時，比較不會白扣魔力。

### 畫面

- 標題畫面換成 Saturn 版光碟附的原畫，加上日文標誌和中文副標題。原本的標誌和飄動的樹葉不顯示。
- GAME OVER 畫面換了字樣和引言。載入畫面改成「血脈覺醒中」加三個點的動畫，下方換成日版的標誌。
- 狀態列的角色名牌改成中文。阿魯卡多的「HP」兩字加粗，改成亮綠色。
- 進入區域時的大字地名多停留約 2 秒。
- 製作名單加三行、標題和 GAME OVER 畫面各加一行、「額外設定」加一列，都是繁體中文化的署名。原本的名單沒有刪。
- 光碟尾端多了 300 個無聲的磁區，避免有些模擬器把最後幾句日文語音截斷。

## 常見問題

**可以改回原本的搓招按法嗎？** 不行，這一版沒有開關。想用原本的按法請玩上游的英文版。

**可以直接套在 PS1 原版光碟上嗎？** 不行，一定要先做出英文版 Ultimate v1.5。

**我沒有 Saturn 或 PSP 那一片，可以玩嗎？** 不行。做英文版和做繁中版都需要這兩片。

**我的映像是 .cso 或 .chd，可以用嗎？** 不能直接用，請先還原成原本的 .iso 或 .bin。工具只收內容與上表完全相同的映像。

**可以套在 Ultimate v1.6 上嗎？** 不行，這一版只對應 v1.5。之後會另出以 v1.6 為底的 V1.1。

**現在的存檔以後能用嗎？** 遊戲內存到記憶卡的存檔可以帶到以 v1.6 為底的 V1.1，升級前先備份記憶卡。模擬器的即時存檔不能共用。

**按鍵和招式表對不上？** 到按鍵設定頁按「復位預設鍵」。

**實體主機能玩嗎？** 還沒有測過，目前只在模擬器上跑過。

**有人從頭到尾玩過一遍嗎？** 校對者夏祤天已經從頭玩到通關，玩的是定稿前的測試版。測試版和這次發布的差在：多了金手指選項，標題畫面和 GAME OVER 畫面後來改過。這次發布的成品本身，還沒有人再從頭玩一遍。遇到問題請照下一節回報。

## 回報問題

請到這個專案的 [Issues](https://github.com/lming888/sotn-ultimate-zhTW/issues)，附上截圖、角色、地點、選的配音和使用的模擬器。錯字與譯文建議也歡迎。

英文版也有的問題屬於上游，請不要拿中文版的問題去打擾原作者。也請依上游的要求，不要到 sotn-decomp 的官方 Discord 討論這個改版。

## 贊助

如果你喜歡這個繁中版，想支持我投入的時間，可以請我喝杯咖啡：[Ko-fi](https://ko-fi.com/ming888)。

完全自願：贊助的是我花在中文化上的時間，不是遊戲本身，我也不是拿這款遊戲營利。遊戲的權利屬於 KONAMI。所有內容免費提供，贊助不是下載或使用的條件，也不會解鎖任何東西；贊助只針對我的翻譯與修補，與 KONAMI、與上游作者的程式和美術無關。

在台灣不方便用 Ko-fi 的話，可以用銀行 App 的掃碼轉帳掃下面的 QR（LINE Bank，銀行代碼 824）；同樣完全自願，條件與上面相同。

<img src="docs/media/linebank-qr.png" alt="LINE Bank 轉帳 QR" width="220">

這個繁中版不販售，也請不要拿去販售。

## 從原始碼建置

看 [docs/zh-TW/building.md](docs/zh-TW/building.md)。譯名表在 [docs/zh-TW/glossary.md](docs/zh-TW/glossary.md)，想幫忙請看 [docs/zh-TW/contributing.md](docs/zh-TW/contributing.md)。上游原本的 README 保留在 [README.upstream.md](README.upstream.md)。

## 署名與致謝

真說繁中化烈傳_TW:Ming Liu _V1.0_2027

試玩與校對：夏祤天

SOTN Ultimate 原作者：[Renan Bianchi](https://github.com/renanbianchi/sotn-ultimate)

上游 v1.5 的致謝名單，全部保留：

- Konami：《Castlevania: Symphony of the Night》（PlayStation，1997）、《Akumajou Dracula X: Gekka no Yasoukyoku》（Sega Saturn，1998）、《Castlevania: The Dracula X Chronicles》（PSP，2007）
- sotn-decomp 專案（Xeeynamo 與所有貢獻者）：反編譯與 Saturn、PSP 的研究和工具，沒有它就沒有這個改版
- Xeeynamo：mods/mariapsp-forpsx（sotn-decomp #2638），第一個能在 PS1 上玩的 PSP 瑪莉亞
- sozud：tools/maria-sfx 與 PSP 瑪莉亞的語音支援（sotn-decomp #3457）
- Knight0fDragon：Saturn 版英文翻譯（v1.021），Saturn 敵人的英文圖鑑說明，經他同意使用
- Gemini（程式）、throughhim413（翻譯）、Tom（編輯）：2009 年 Saturn 日文劇本的英文重譯，經他們同意使用
- Sakitoshi：Saturn 瑪莉亞的按鍵配置
- The Castlevania Wiki（Fandom）：Saturn 版獨有道具的參考資料
- Redump：光碟檢查碼

中文字型：Fusion Pixel（內含 Ark Pixel、Cubic 11、Galmuri、精品點陣體 9×9）、思源宋體，授權條文在 `mods/sotn-ultimate/zhtw/font/`。

## 授權

程式碼採 [AGPL-3.0-or-later](LICENSE)，與上游相同。字型依各自的授權（主要是 SIL OFL 1.1）。

**補丁和這個 repo 裡有什麼：**

- **沒有光碟映像，補丁裡也沒有從光碟取出的程式、圖和音樂。** 標題畫面的插圖與日文標誌、讀取畫面的標誌、PSP 版瑪莉亞狀態列的底圖，權利屬於 KONAMI，由工具從你自己的 Saturn 和 PSP 光碟取出。GAME OVER 畫面蓋住英文引言的沙地，也是由工具從你自己光碟的同一張圖上複製旁邊的沙。
- **怎麼確認的：** 把補丁和 PS1 美版、PS1 日版、Saturn 日版、PSP 美版的光碟，以及英文版 Ultimate v1.5 逐一比對，找連續 32 位元組以上的相同內容。除了直接比，也比了錯開 1 到 7 個位元的情況，以及壓縮的圖解開之後的內容。補丁自帶的資料裡，除了整片空白這類填充，相同的只剩兩段程式位址表，那是編譯時產生的連續數字，不是遊戲的圖文。
- **補丁自帶的圖：** 文字圖案由我們製作；GAME OVER 畫面的紅銀色字樣由校對者夏祤天以 AI 工具產生。
- **這個頁面的截圖是遊戲畫面，** 看得到官方插圖與標誌，只用來說明。
- **這個 repo 是上游的分支。** 上游原始碼本來就有的內容（例如怪物的英文說明、動作與音效的數值表），照 AGPL 跟著保留。

依 AGPL 第 5 條標示：這是 SOTN Ultimate v1.5 的修改版，由 Ming Liu 修改，修改期間為 2026-12-02 到 2026-12-31。改了哪些檔案可以看提交紀錄。

《惡魔城》與《月下夜想曲》的權利屬於 KONAMI，本專案是不收費的同好作品，與 KONAMI 無關。

## English

**Works only with the English SOTN Ultimate v1.5. The latest upstream version, v1.6, will not work: choose v1.5 when you download the builder.**

Traditional Chinese (Taiwan) localization of **SOTN Ultimate (PS1 Version) v1.5** by Renan Bianchi, made as a fork with his permission. All of the original work is his and the contributors' credited above; no line of the in-game credits was removed.

**This build also changes gameplay, with no switch to turn it off:** the special moves of all four characters use easy inputs (a single button, or a direction tapped twice plus a button) in place of the original command inputs; Gravity Boots are Up + Triangle and work repeatedly in the air; R1 and L1 can cut a few moves short to start the next one; Richter's blade dash and the PSP Maria's two moves are ground only; dialogue can be skipped only once it has been seen (upstream: always); the Japanese dub is the default. The full table is in [the Chinese section](#除了中文化還改了什麼).

**You need 3 original discs, and you end up with 1 Chinese .bin.** Two steps:

| Step | Put in | Made with | You get |
|---|---|---|---|
| 1: English version | 3 files: PS1 (USA), Saturn (Japan), PSP (USA) | upstream's web page `builder.html` | 1 file: the English v1.5 .bin |
| 2: Chinese version | 3 files: the English .bin, Saturn (Japan), PSP (USA), and the 7 files of the release | `zhtw_patch`, run once | 1 file: `SOTN_Ultimate_zhTW_V1.0.bin` |

The PS1 disc is not needed again in step 2: it is already in the English version. Saturn and PSP are, because the tool takes the title screen's pictures from your own discs.

- **What the patch has in it:** no program, picture or music taken from a disc. The title picture, the Japanese logos and the PSP Maria's status plate are Konami's; the tool takes them from your own Saturn and PSP discs. The sand over the Game Over screen's English quote is copied by the tool from elsewhere on the same picture of your own disc. What comes with the patch: our own lettering, and the red and silver GAME OVER letters, which 夏祤天, who playtested and proofread this version, made with an AI tool.
- The patch was compared with the PS1 (USA and Japan), Saturn and PSP discs and with the English v1.5 disc, also shifted by 1 to 7 bits and with packed pictures unpacked. Apart from filler such as blank areas, the only stretches of 32 bytes or more in common are two tables of program addresses.
- The screenshots on this page show the game, official art and logo included, for illustration only. This repository is a fork: what upstream's source already has, such as the English bestiary texts and the tables of numbers for animations and sound, is kept with it under the AGPL.
- **How to:** step 1, build the English v1.5 disc from your own three discs with the upstream [v1.5 builder](https://github.com/renanbianchi/sotn-ultimate/releases/tag/v1.5). Step 2, put 3 files (that .bin, your Saturn Track 1 .bin and your PSP .iso) in one folder with the 7 files from [Releases](https://github.com/lming888/sotn-ultimate-zhTW/releases/tag/zh-tw-v1.0), then run `zhtw_patch.bat` (Windows) or `perl zhtw_patch.pl` (macOS, Linux). It tells the discs apart by their contents, makes the disc and checks it: MD5 `02ba76843635b80dc67780b3ea1e5581`.
- Only unmodified images with the MD5s in the table above are accepted; v1.6, the retail disc alone and modified or compressed images are refused, with the reason.
- Tested on emulators only, not on real hardware. The proofreader, 夏祤天, has played it from start to finish, on a test version made before this one. That version differs from this release in these ways: it had a cheat option, and the title and Game Over screens were changed afterwards. Nobody has yet played this exact release from start to finish.
- If you like it, you can [buy me a coffee](https://ko-fi.com/ming888) for the time I put into the localization. It is entirely voluntary: everything is free, a donation is not a condition for anything and unlocks nothing, and I am not making money from the game. It has nothing to do with Konami or with the upstream author's work.
- Code: AGPL-3.0-or-later. *Castlevania* and *Symphony of the Night* are Konami's; this project is not affiliated with or endorsed by Konami.
