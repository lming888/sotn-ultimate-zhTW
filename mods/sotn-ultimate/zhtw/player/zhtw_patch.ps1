# SPDX-License-Identifier: AGPL-3.0-or-later
# SOTN Ultimate 繁體中文版：用玩家自己的三個光碟映像做出成品（Windows）。
# 平常執行 zhtw_patch.bat 就好。也可以：zhtw_patch.ps1 [映像所在的資料夾]
# The same work as zhtw_patch.pl (macOS, Linux): whole numbers only, the same disc byte for byte.
# The patch's format: mods/sotn-ultimate/tools/zh_make_patch.py; the title's picture: zh_title_art.py;
# the PSP Maria's plate: zh_mar2_hud.py.
param([string]$Folder)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $Folder) { $Folder = $here }
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
$code = @'
using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

public class SotnStop : Exception { public SotnStop(string m) : base(m) { } }

public static class SotnZhtw
{
    const string DAT = "SOTN_Ultimate_zhTW_V1.0.dat", OUT = "SOTN_Ultimate_zhTW_V1.0.bin";
    const int W = 512, H = 240, SECTOR = 2352;
    // the finished disc, written here: the patch file is not asked what it should be
    const long SIZE = 716263968;
    const string SHA256SUM = "ab601718f17860311f39a8b24e4d6b77cbf596e4cebddddbd421743a66b37619";

    // Sum: its MD5 (the finished disc: SHA-256)
    class Disc { public string Key, Sum, Name; public long Size; public Disc(string k, long s, string m, string n) { Key = k; Size = s; Sum = m; Name = n; } }
    static readonly List<Disc> Known = new List<Disc> {
        new Disc("base", 715485456, "bff57a70f92e84b0812b57a85450c35c", "SOTN Ultimate v1.5 英文版"),
        new Disc("ss", 481720176, "32f037579707e192320db6e8f24ef571", "Saturn 日版《月下夜想曲》（T-9527G，v1.400）Track 1"),
        new Disc("psp", 1111359488, "9734bc89f4956324c28df897e25f1a71", "PSP 美版《The Dracula X Chronicles》（ULUS-10277）"),
        new Disc("ps1", 538655040, "acbb3a2e4a8f865f363dc06df147afa2", "PS1 美版原片（SLUS-00067）Track 1"),
        new Disc("v16", 677667648, "bb540de60ee3b245ae793847ffef39ab", "SOTN Ultimate v1.6 英文版"),
        new Disc("v14", 704762688, "901d74656aedbd8da3050d6a3716f32f", "SOTN Ultimate v1.4 英文版"),
        new Disc("v13", 684653088, "d91b259ffca3de1d3449a48755f0818e", "SOTN Ultimate v1.3 英文版"),
        new Disc("done", SIZE, SHA256SUM, "繁體中文版 V1.0 成品"),
    };
    static readonly Dictionary<string, string> Why = new Dictionary<string, string> {
        { "ps1", "這是做 Ultimate 的材料，不能直接用。請先用上游 v1.5 的 builder.html 做出英文版。" },
        { "v16", "版本太新。這一版只對應 v1.5，請用上游 v1.5 的 builder.html 重做。" },
        { "v14", "版本太舊。請用上游 v1.5 的 builder.html 重做。" },
        { "v13", "版本太舊。請用上游 v1.5 的 builder.html 重做。" },
        { "done", "這是已經做好的成品，可以直接玩。" },
    };
    static readonly string[][] Need = {
        new[] { "base", "SOTN Ultimate v1.5 英文版（用上游 v1.5 的 builder.html 做，.bin）" },
        new[] { "ss", "Saturn 日版《月下夜想曲》T-9527G v1.400，Track 1 的 .bin（481,720,176 位元組）" },
        new[] { "psp", "PSP 美版《Castlevania: The Dracula X Chronicles》ULUS-10277 的 .iso（1,111,359,488 位元組）" },
    };

    static void Say(string s) { Console.WriteLine(s); }

    // like: the hash it is compared with (64 digits: SHA-256, else MD5)
    static string HashOf(string path, string like)
    {
        using (HashAlgorithm m = like.Length == 64 ? (HashAlgorithm)SHA256.Create() : MD5.Create())
        using (FileStream f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20))
            return BitConverter.ToString(m.ComputeHash(f)).Replace("-", "").ToLowerInvariant();
    }

    static byte[] Take(Stream f, long at, int n, string what)
    {
        byte[] b = new byte[n];
        f.Seek(at, SeekOrigin.Begin);
        for (int k = 0; k < n; )
        {
            int g = f.Read(b, k, n - k);
            if (g <= 0) throw new SotnStop(what);
            k += g;
        }
        return b;
    }

    // what a file that is none of the known discs looks like, from its first bytes; "" for no disc at all
    static string LooksLike(string path)
    {
        byte[] b;
        using (FileStream f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
            b = Take(f, 0, (int)Math.Min(f.Length, 4 << 20), "讀檔時出錯。");
        string s = Encoding.GetEncoding(28591).GetString(b);
        if (s.StartsWith("CISO", StringComparison.Ordinal)) return "壓縮過的映像（.cso）。請先還原成原本的 .iso";
        if (s.StartsWith("MComprHD", StringComparison.Ordinal)) return "壓縮過的映像（.chd）。請先還原成原本的 .bin 或 .iso";
        if (s.StartsWith("PK\u0003\u0004", StringComparison.Ordinal) || s.StartsWith("7z\u00BC\u00AF", StringComparison.Ordinal) || s.StartsWith("Rar!", StringComparison.Ordinal)) return "壓縮檔。請先解壓縮";
        int i = s.IndexOf("SEGA SEGASATURN", 0, Math.Min(s.Length, 48), StringComparison.Ordinal);
        if (i >= 0)
            return "Saturn 光碟（" + Regex.Replace(s.Substring(i + 32, 16), "[^\\x21-\\x7E]+", " ") + "），但不是需要的那一份映像。要 T-9527G v1.400 的 Track 1（Redump 格式）";
        Match m = Regex.Match(s, "U[LC][A-Z]{2}-?[0-9]{5}");
        if (m.Success) return "PSP 光碟（" + m.Value + "），但不是需要的那一份映像。要美版 ULUS-10277 未修改的 .iso";
        m = Regex.Match(s, "S[LC][A-Z]{2}[_-][0-9]{3}\\.?[0-9]{2}");
        if (m.Success) return "PS1 光碟（" + m.Value + "），但不是需要的那一份。要的是 SOTN Ultimate v1.5 英文版，而且只能用 PS1 美版原片（SLUS-00067）來做，其他地區的版本做不出來";
        return "";
    }

    // ------------------------------------------------------------ the title's picture (zh_title_art.py)
    static void Halo(int[] dots, int[] mask, int w, int h, int x0, int y0, int num, int den)
    {
        for (int y = Math.Max(0, y0 - 2); y < Math.Min(H, y0 + h + 2); y++)
            for (int x = Math.Max(0, x0 - 2); x < Math.Min(W, x0 + w + 2); x++)
            {
                int e = 0;
                for (int j = Math.Max(0, y - y0 - 2); j < Math.Min(h, y - y0 + 3); j++)
                    for (int i = Math.Max(0, x - x0 - 2); i < Math.Min(w, x - x0 + 3); i++)
                        if (mask[j * w + i] > e) e = mask[j * w + i];
                if (e == 0) continue;
                for (int c = 0; c < 3; c++)
                {
                    int o = (y * W + x) * 3 + c;
                    dots[o] = dots[o] * (den - num * e) / den;
                }
            }
    }

    static void Lay(int[] dots, int[] mask, int w, int h, int x0, int y0, int[] col)
    {
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                int m = mask[y * w + x];
                if (m == 0) continue;
                for (int c = 0; c < 3; c++)
                {
                    int o = ((y0 + y) * W + x0 + x) * 3 + c;
                    dots[o] = (dots[o] * (15 - m) + col[y * 3 + c] * m + 7) / 15;
                }
            }
    }

    class Recipe
    {
        byte[] b; int p;
        public Recipe(byte[] d, int at) { b = d; p = at; }
        public int[] Get(int n, int size)
        {
            int[] v = new int[n];
            for (int i = 0; i < n; i++, p += size)
                v[i] = size == 1 ? b[p] : size == 2 ? BitConverter.ToUInt16(b, p) : BitConverter.ToInt32(b, p);
            return v;
        }
    }

    static byte[] TitlePicture(byte[] data, int at, Stream ss, Stream psp)
    {
        Recipe r = new Recipe(data, at);
        int[] n8 = r.Get(8, 4);
        int cx = n8[0], dx = n8[1], cy = n8[2], dy = n8[3], edge = n8[4], fade = n8[5];
        long lba = n8[6], ftAt = n8[7];
        int[] lut = r.Get(3 * 5 * 17, 1), from = r.Get(4, 2), to = r.Get(4, 2), cut = r.Get(8, 2), tab = r.Get(2 * 32 * 3, 1);
        int nr = r.Get(1, 2)[0];
        int[] red = r.Get(2 * nr, 2);
        int[][] mask = new int[3][], place = new int[3][], cols = new int[3][];
        for (int k = 0; k < 3; k++)
        {
            place[k] = r.Get(4, 2);
            int mh = place[k][3];
            if (k < 2) cols[k] = r.Get(3 * mh, 1);
            else { cols[k] = new int[3 * mh]; for (int i = 0; i < 3 * mh; i++) cols[k][i] = 248; }
            mask[k] = r.Get(place[k][2] * mh, 1);
        }
        int[] pal = r.Get(256, 2), column = r.Get(32, 1);
        // the painting: OMAKE/24/DX02.BMP
        const int BW = 576, BH = 768;
        int pieces = (54 + BW * BH * 3 + 2047) / 2048;
        byte[] bmp = new byte[pieces * 2048];
        for (int i = 0; i < pieces; i++) Take(ss, (lba + i) * SECTOR + 16, 2048, "讀 Saturn 映像時出錯。").CopyTo(bmp, i * 2048);
        if (bmp[0] != 'B' || bmp[1] != 'M') throw new SotnStop("Saturn 映像裡的圖不對。");
        int[] dots = new int[W * H * 3];
        for (int y = 0; y < H; y++)
            for (int x = 0; x < edge; x++)
            {
                int[] sum = new int[3];
                for (int j = 0; j < 4; j++)
                {
                    int row = 54 + (BH - 1 - (int)(((long)cy + (long)(8 * y + 2 * j + 1) * dy) >> 16)) * BW * 3;
                    for (int i = 0; i < 4; i++)
                    {
                        int o = row + 3 * (int)(((long)cx + (long)(8 * x + 2 * i + 1) * dx) >> 16);
                        sum[0] += bmp[o + 2]; sum[1] += bmp[o + 1]; sum[2] += bmp[o];
                    }
                }
                int a = x >> 7, g = x & 127, left = edge - x;
                for (int c = 0; c < 3; c++)
                {
                    int z = (sum[c] + 8) >> 4, k = z >> 4, f = z & 15, q = (c * 5 + a) * 17 + k;
                    int v = ((lut[q] * (16 - f) + lut[q + 1] * f) * (128 - g) + (lut[q + 17] * (16 - f) + lut[q + 18] * f) * g + 1024) >> 11;
                    dots[(y * W + x) * 3 + c] = left < fade ? v * left / fade : v;
                }
            }
        // the Japanese logo: hdbin/f_title0.bin
        byte[] ft = Take(psp, ftAt, 32 * 8192, "讀 PSP 映像時出錯。");
        int[,] where = new int[16, 2];
        for (int i = 0; i < 32; i++) where[column[i], ((i << 6) & 128) >> 7] = i * 8192;
        int[] clut = new int[256];
        for (int k = 0; k < 8; k++)
            for (int i = 0; i < 32; i++) clut[k * 32 + i] = BitConverter.ToUInt16(ft, where[k, 1] + 112 * 64 + 2 * i);
        int[,] tone = new int[2, 256];
        for (int t = 0; t < 2; t++)
            for (int i = 0; i < 256; i++)
                tone[t, i] = (t * 32 + Math.Max(clut[i] & 31, Math.Max(clut[i] >> 5 & 31, clut[i] >> 10 & 31))) * 3;
        int sx = from[0], sy = from[1], sw = from[2], sh = from[3], x0 = to[0], y0 = to[1], w = to[2], h = to[3];
        int[] alpha = new int[w * h], colour = new int[w * h * 3];
        for (int y = 0; y < h; y++)
            for (int j = 0; j < 4; j++)
            {
                int v = sy + (8 * y + 2 * j + 1) * sh / (8 * h), first = 0;
                for (int e = 0; e < nr; e++) if (red[2 * e] <= v) first = red[2 * e + 1];
                for (int x = 0; x < w; x++)
                    for (int i = 0; i < 4; i++)
                    {
                        int u = sx + (8 * x + 2 * i + 1) * sw / (8 * w);
                        int n = ft[where[8 + (u >> 6), 0] + v * 64 + (u & 63)];
                        if (clut[n] == 0 || (cut[0] <= u && u < cut[2] && cut[1] <= v && v < cut[3])
                            || (cut[4] <= u && u < cut[6] && cut[5] <= v && v < cut[7])) continue;
                        int t = tone[u >= first ? 1 : 0, n], o = y * w + x;
                        alpha[o]++;
                        for (int c = 0; c < 3; c++) colour[o * 3 + c] += tab[t + c];
                    }
            }
        Halo(dots, alpha, w, h, x0, y0, 3, 80);
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                int a = alpha[y * w + x];
                if (a == 0) continue;
                for (int c = 0; c < 3; c++)
                {
                    int o = ((y0 + y) * W + x0 + x) * 3 + c;
                    dots[o] = (dots[o] * (16 - a) + colour[(y * w + x) * 3 + c] + 8) >> 4;
                }
            }
        // our text
        Halo(dots, mask[0], place[0][2], place[0][3], place[0][0], place[0][1], 3, 75);
        for (int k = 0; k < 3; k++) Lay(dots, mask[k], place[k][2], place[k][3], place[k][0], place[k][1], cols[k]);
        // the 256 colours
        byte[] res = new byte[W * H + 512];
        int[] near = new int[32768];
        for (int i = 0; i < near.Length; i++) near[i] = -1;
        for (int i = 0; i < W * H; i++)
        {
            int cr = (dots[3 * i] * 31 + 127) / 255, cg = (dots[3 * i + 1] * 31 + 127) / 255, cb = (dots[3 * i + 2] * 31 + 127) / 255;
            int k = cr | cg << 5 | cb << 10;
            if (near[k] < 0)
            {
                int best = 1 << 30;
                for (int c = 0; c < 256; c++)
                {
                    int a = (pal[c] & 31) - cr, b = (pal[c] >> 5 & 31) - cg, d = (pal[c] >> 10 & 31) - cb, e = a * a + b * b + d * d;
                    if (e < best) { best = e; near[k] = c; }
                }
            }
            res[i] = (byte)near[k];
        }
        for (int i = 0; i < 256; i++)
        {
            int c = pal[i] == 0 ? 0x8000 : pal[i];
            res[W * H + 2 * i] = (byte)c;
            res[W * H + 2 * i + 1] = (byte)(c >> 8);
        }
        return res;
    }

    // ------------------------------------------------------------ the PSP Maria's plate (zh_mar2_hud.py)
    static byte[] PlatePicture(byte[] data, int at, Stream psp)
    {
        Recipe r = new Recipe(data, at);
        int[] src = r.Get(2, 4), area = r.Get(4, 2), q = r.Get(6, 2);
        int ink = q[0], navy = q[1], px = q[2], py = q[3], pw = q[4], ph = q[5];
        int[] name = r.Get(pw * ph, 1);
        byte[] s = Take(psp, src[0], src[1], "讀 PSP 映像時出錯。");
        // unpacked: 128 x 128 dots, a half-byte each
        int[] half = new int[2 * s.Length];
        for (int k = 0; k < s.Length; k++) { half[2 * k] = s[k] >> 4; half[2 * k + 1] = s[k] & 15; }
        const int N = 128 * 128;
        int[] dot = new int[N];
        int i = 16, n = 0;
        while (true)
        {
            int op = half[i++];
            if (op == 15) break;
            int v = 0, c = 0;
            if (op >= 7)    // the dictionary's: an op with its number
            {
                int kind = half[(op - 7) * 2], num = half[(op - 7) * 2 + 1];
                if (kind == 6) c = num + 3; else { v = num; c = kind; }
            }
            else if (op == 0) { c = half[i] * 16 + half[i + 1] + 19; i += 2; }
            else if (op == 1) { v = half[i++]; c = 1; }
            else if (op == 2) { v = half[i++]; c = 2; }
            else if (op == 5) { v = half[i]; c = half[i + 1] + 3; i += 2; }
            else if (op == 6) { c = half[i++] + 3; }
            else for (int k = 1; k < op; k++) dot[n++] = half[i++];    // 3: two dots, 4: three
            for (int k = 0; k < c; k++) dot[n++] = v;
        }
        if (n != N) throw new SotnStop("PSP 映像裡的圖不對。");
        // the name taken off, ours put on
        for (int y = area[1]; y <= area[3]; y++)
            for (int x = area[0]; x <= area[2]; x++)
                if (dot[y * 128 + x] == ink) dot[y * 128 + x] = navy;
        for (int y = 0; y < ph; y++)
            for (int x = 0; x < pw; x++)
                if (name[y * pw + x] != 0) dot[(py + y) * 128 + px + x] = ink;
        // packed again; 256 + an op and its number: one half-byte if the dictionary has it
        int[] res = new int[4 * N], count = new int[128];
        int m = 0;
        i = 0;
        while (i < N)
        {
            int v = dot[i], run = 1;
            while (i + run < N && dot[i + run] == v) run++;
            while (run >= 2)
            {
                int c = 2;
                if (v == 0 && run >= 19)
                {
                    c = Math.Min(run, 274);
                    res[m++] = 0; res[m++] = (c - 19) >> 4; res[m++] = (c - 19) & 15;
                }
                else if (run >= 3)
                {
                    c = Math.Min(run, 18);
                    if (v != 0) { res[m++] = 5; res[m++] = v; res[m++] = c - 3; }
                    else { res[m++] = 256 + 96 + c - 3; count[96 + c - 3]++; }
                }
                else { res[m++] = 256 + 32 + v; count[32 + v]++; }
                i += c;
                run -= c;
            }
            if (run == 0) continue;
            int j = i;
            while (i < N && !(i + 1 < N && dot[i + 1] == dot[i])) i++;
            for (; i - j >= 3; j += 3) { res[m++] = 4; res[m++] = dot[j]; res[m++] = dot[j + 1]; res[m++] = dot[j + 2]; }
            if (i - j == 2) { res[m++] = 3; res[m++] = dot[j]; res[m++] = dot[j + 1]; }
            else if (i - j == 1) { res[m++] = 256 + 16 + dot[j]; count[16 + dot[j]]++; }
        }
        int[] code = new int[2 * m + 24], shorter = new int[128];
        n = 0;
        for (int k = 0; k < 8; k++)    // the eight used most; of as many, the lower number
        {
            int best = 0;
            for (int d = 1; d < 128; d++) if (count[d] > count[best]) best = d;
            code[n++] = best >> 4; code[n++] = best & 15;
            if (best != 0) shorter[best] = 7 + k;
            count[best] = 0;
        }
        for (int k = 0; k < m; k++)
        {
            int t = res[k];
            if (t < 16) code[n++] = t;
            else if (shorter[t - 256] != 0) code[n++] = shorter[t - 256];
            else { code[n++] = (t - 256) >> 4; code[n++] = t & 15; }
        }
        code[n++] = 15;
        while (n % 8 != 0) code[n++] = 0;
        byte[] made = new byte[n / 2];
        for (int k = 0; k < made.Length; k++) made[k] = (byte)(code[2 * k] << 4 | code[2 * k + 1]);
        return made;
    }

    // ------------------------------------------------------------ a Mode 2 Form 1 sector's checksums
    static uint[] edc;
    static byte[] eccF, eccB;

    static void Parity(byte[] s, int major, int minor, int mult, int inc, int dest)
    {
        // s: the sector, its header read as 0; the places count from byte 12
        int size = major * minor;
        for (int m = 0; m < major; m++)
        {
            int i = (m >> 1) * mult + (m & 1);
            byte a = 0, b = 0;
            for (int k = 0; k < minor; k++)
            {
                byte t = i < 4 ? (byte)0 : s[i + 12];
                i += inc;
                if (i >= size) i -= size;
                a = eccF[a ^ t];
                b ^= t;
            }
            a = eccB[eccF[a] ^ b];
            s[dest + m] = a;
            s[dest + m + major] = (byte)(a ^ b);
        }
    }

    static void FinishSector(byte[] s)
    {
        if (edc == null)
        {
            edc = new uint[256]; eccF = new byte[256]; eccB = new byte[256];
            for (uint i = 0; i < 256; i++)
            {
                uint e = i;
                for (int k = 0; k < 8; k++) e = (e & 1) != 0 ? (e >> 1) ^ 0xD8018001 : e >> 1;
                edc[i] = e;
                uint j = ((i << 1) ^ ((i & 0x80) != 0 ? 0x11Du : 0u)) & 0xFF;
                eccF[i] = (byte)j;
                eccB[i ^ j] = (byte)i;
            }
        }
        uint x = 0;
        for (int i = 16; i < 2072; i++) x = (x >> 8) ^ edc[(x ^ s[i]) & 0xFF];
        BitConverter.GetBytes(x).CopyTo(s, 2072);
        Parity(s, 86, 24, 2, 86, 2076);
        Parity(s, 52, 43, 86, 88, 2248);
    }

    // ------------------------------------------------------------ the work
    static byte[] data;
    static int p;

    static long Varint()
    {
        long v = 0;
        for (int s = 0; ; s += 7)
        {
            byte c = data[p++];
            v |= (long)(c & 127) << s;
            if (c < 128) return v;
        }
    }

    static string PathOf(string dir, string name) { return Path.Combine(dir, name); }

    // 0: made (or already there); 1: stopped, said why
    public static int Run(string here, string dir)
    {
        try { return Work(here, dir); }
        catch (SotnStop e) { Say(""); Say(e.Message); }
        catch (IOException e) { Say(""); Say("讀寫檔案時出錯：" + e.Message); Say("請確認硬碟還有 1 GB 以上的空間，檔案沒有被別的程式開著。"); }
        catch (UnauthorizedAccessException e) { Say(""); Say("沒有權限讀寫檔案：" + e.Message); }
        Say(""); Say("沒有做出成品。");
        return 1;
    }

    static int Work(string here, string dir)
    {
        if (!Directory.Exists(dir)) throw new SotnStop("找不到資料夾：" + dir);
        string dat = PathOf(here, DAT);
        if (!File.Exists(dat)) dat = PathOf(dir, DAT);
        if (!File.Exists(dat)) throw new SotnStop("找不到補丁檔 " + DAT + "。\n請把它和這支程式放在同一個資料夾。");
        data = File.ReadAllBytes(dat);
        string broken = DAT + " 不完整或損壞，請重新下載。";
        if (data.Length <= 52 || Encoding.ASCII.GetString(data, 0, 8) != "SZTW0003") throw new SotnStop(broken);
        int nrec = BitConverter.ToInt32(data, 32), nplate = BitConverter.ToInt32(data, 36), nfix = BitConverter.ToInt32(data, 40);
        int nops = BitConverter.ToInt32(data, 44), nlit = BitConverter.ToInt32(data, 48);
        if (data.Length != 52L + nrec + nplate + nfix + nops + nlit) throw new SotnStop(broken);

        Say("資料夾：" + dir);
        Say("辨認映像中，請稍候。");
        Say("");
        Dictionary<string, string> have = new Dictionary<string, string>();
        string[] files = Directory.GetFiles(dir);
        Array.Sort(files, StringComparer.Ordinal);
        foreach (string path in files)
        {
            string name = Path.GetFileName(path);
            if (name == DAT || name.EndsWith(".part", StringComparison.Ordinal)) continue;
            long n = new FileInfo(path).Length;
            if (n < 1 << 20) continue;
            Disc hit = null, same = Known.Find(k => k.Size == n);
            string why = "";
            if (same != null)
            {
                string m = HashOf(path, same.Sum);
                hit = Known.Find(k => k.Size == n && k.Sum == m);
                if (hit == null) why = "大小和「" + same.Name + "」一樣，但內容不同：檔案被改過或損壞了";
            }
            if (hit != null)
            {
                Say("  " + name);
                Say("    是「" + hit.Name + "」。" + (Why.ContainsKey(hit.Key) ? Why[hit.Key] : "可以用。"));
                if (!have.ContainsKey(hit.Key)) have[hit.Key] = path;
                continue;
            }
            if (why == "") why = LooksLike(path);
            if (why != "") { Say("  " + name); Say("    " + why + "。"); }
        }
        if (have.ContainsKey("done")) { Say(""); Say("成品已經做好了，不用再做一次。"); return 0; }
        string missing = "";
        foreach (string[] q in Need) if (!have.ContainsKey(q[0])) missing += "  - " + q[1] + "\n";
        if (missing != "") throw new SotnStop("還缺這些：\n" + missing + "請把它們放到同一個資料夾再執行一次。檔名不限。");
        string result = PathOf(dir, OUT), part = result + ".part";
        if (File.Exists(result)) throw new SotnStop("資料夾裡已經有 " + OUT + "，但不是正確的成品。\n請先把它改名或移走，再執行一次。");

        Say("");
        Say("三片都對。取出圖片，合成標題畫面和瑪莉亞的狀態列。");
        string got;
        try
        {
            using (FileStream b0 = new FileStream(have["base"], FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 16))
            using (FileStream b1 = new FileStream(have["psp"], FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 16))
            using (FileStream ss = new FileStream(have["ss"], FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 16))
            using (FileStream o = new FileStream(part, FileMode.Create, FileAccess.ReadWrite, FileShare.None, 1 << 20))
            {
                byte[] title = TitlePicture(data, 52, ss, b1), plate = PlatePicture(data, 52 + nrec, b1), buf = new byte[1 << 20];
                Say("做出光碟。");
                p = 52 + nrec + nplate + nfix;
                int pend = p + nops;
                long[] end = new long[6];
                while (p < pend)
                {
                    long t = Varint(), n = t >> 3;
                    int kind = (int)(t & 7);
                    if (kind == 4)
                    {
                        byte c = data[p++];
                        int m = (int)Math.Min(n, buf.Length);
                        for (int i = 0; i < m; i++) buf[i] = c;
                        for (; n > 0; n -= m) o.Write(buf, 0, (int)Math.Min(n, m));
                        continue;
                    }
                    long z = Varint(), at = end[kind] + ((z & 1) != 0 ? -((z + 1) >> 1) : z >> 1);
                    end[kind] = at + n;
                    if (kind == 2) { o.Write(title, (int)at, (int)n); continue; }
                    if (kind == 3) { o.Write(data, pend + (int)at, (int)n); continue; }
                    if (kind == 5) { o.Write(plate, (int)at, (int)n); continue; }
                    FileStream s = kind == 0 ? b0 : b1;
                    if (s.Position != at) s.Seek(at, SeekOrigin.Begin);
                    while (n > 0)
                    {
                        int k = s.Read(buf, 0, (int)Math.Min(n, buf.Length));
                        if (k <= 0) throw new SotnStop("讀映像時出錯。");
                        o.Write(buf, 0, k);
                        n -= k;
                    }
                }
                for (int i = 0; i < nfix; i += 4)
                {
                    long at = (long)BitConverter.ToInt32(data, 52 + nrec + nplate + i) * SECTOR;
                    byte[] s = Take(o, at, SECTOR, "讀成品時出錯。");
                    FinishSector(s);
                    o.Seek(at, SeekOrigin.Begin);
                    o.Write(s, 0, SECTOR);
                }
            }
            Say("核對成品。");
            got = HashOf(part, SHA256SUM);
            if (got != SHA256SUM) throw new SotnStop("成品的檢查碼不對，已經刪掉。\n應該是 " + SHA256SUM + "\n做出來 " + got + "\n請重新下載補丁再試一次；還是不行，請回報這兩行。");
        }
        catch { if (File.Exists(part)) File.Delete(part); throw; }
        File.Move(part, result);
        string cue = Path.ChangeExtension(result, ".cue");
        if (!File.Exists(cue)) File.WriteAllText(cue, "FILE \"" + OUT + "\" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n", Encoding.ASCII);
        Say("");
        Say("做好了，內容核對無誤。");
        Say("  " + result);
        Say("  SHA-256 " + got);
        Say("用模擬器開同一個資料夾裡的 .cue。");
        return 0;
    }
}
'@
try { Add-Type -TypeDefinition $code -Language CSharp -ErrorAction Stop }
catch {
    Write-Host '這台電腦的 PowerShell 不能執行內建的程式碼，所以不能用這支工具。'
    Write-Host '可能是公司或學校的安全設定。請換一台電腦，或用 WSL 執行 zhtw_patch.pl。'
    Write-Host $_.Exception.Message
    exit 1
}
$dir = $Folder
if (Test-Path -LiteralPath $dir) { $dir = (Resolve-Path -LiteralPath $dir).ProviderPath }
exit [SotnZhtw]::Run($here, $dir)
