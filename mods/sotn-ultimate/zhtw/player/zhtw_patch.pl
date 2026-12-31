#!/usr/bin/env perl
# SPDX-License-Identifier: AGPL-3.0-or-later
# SOTN Ultimate 繁體中文版：用玩家自己的三個光碟映像做出成品（macOS、Linux）。
#   perl zhtw_patch.pl [映像所在的資料夾]     不寫資料夾，就是這支程式所在的資料夾
# The same work as zhtw_patch.ps1 (Windows): whole numbers only, the same disc byte for byte.
# The patch's format: mods/sotn-ultimate/tools/zh_make_patch.py; the title's picture: zh_title_art.py;
# the PSP Maria's plate: zh_mar2_hud.py.
use strict;
use warnings;
use integer;
use Digest::MD5;
use Digest::SHA;
use File::Basename qw(dirname);
use File::Spec;

my $DAT = 'SOTN_Ultimate_zhTW_V1.0.dat';
my $OUT = 'SOTN_Ultimate_zhTW_V1.0.bin';
my ($W, $H, $SECTOR) = (512, 240, 2352);
# the finished disc, written here: the patch file is not asked what it should be
my ($SIZE, $SHA256) = (716263968, 'ab601718f17860311f39a8b24e4d6b77cbf596e4cebddddbd421743a66b37619');

# what the discs are: key, size, MD5 (the finished disc: SHA-256), name
my @KNOWN = (
    ['base', 715485456, 'bff57a70f92e84b0812b57a85450c35c', 'SOTN Ultimate v1.5 英文版'],
    ['ss', 481720176, '32f037579707e192320db6e8f24ef571', 'Saturn 日版《月下夜想曲》（T-9527G，v1.400）Track 1'],
    ['psp', 1111359488, '9734bc89f4956324c28df897e25f1a71', 'PSP 美版《The Dracula X Chronicles》（ULUS-10277）'],
    ['ps1', 538655040, 'acbb3a2e4a8f865f363dc06df147afa2', 'PS1 美版原片（SLUS-00067）Track 1'],
    ['v16', 677667648, 'bb540de60ee3b245ae793847ffef39ab', 'SOTN Ultimate v1.6 英文版'],
    ['v14', 704762688, '901d74656aedbd8da3050d6a3716f32f', 'SOTN Ultimate v1.4 英文版'],
    ['v13', 684653088, 'd91b259ffca3de1d3449a48755f0818e', 'SOTN Ultimate v1.3 英文版'],
    ['done', $SIZE, $SHA256, '繁體中文版 V1.0 成品'],
);
my %WHY = (
    ps1 => '這是做 Ultimate 的材料，不能直接用。請先用上游 v1.5 的 builder.html 做出英文版。',
    v16 => '版本太新。這一版只對應 v1.5，請用上游 v1.5 的 builder.html 重做。',
    v14 => '版本太舊。請用上游 v1.5 的 builder.html 重做。',
    v13 => '版本太舊。請用上游 v1.5 的 builder.html 重做。',
    done => '這是已經做好的成品，可以直接玩。',
);
my @NEED = (
    ['base', 'SOTN Ultimate v1.5 英文版（用上游 v1.5 的 builder.html 做，.bin）'],
    ['ss', 'Saturn 日版《月下夜想曲》T-9527G v1.400，Track 1 的 .bin（481,720,176 位元組）'],
    ['psp', 'PSP 美版《Castlevania: The Dracula X Chronicles》ULUS-10277 的 .iso（1,111,359,488 位元組）'],
);

sub say_ { print @_, "\n" }
sub fail { say_(''); say_($_) for @_; say_(''); say_('沒有做出成品。'); exit 1 }

sub hash_file {    # like: the hash it is compared with (64 digits: SHA-256, else MD5)
    my ($path, $like) = @_;
    open(my $f, '<:raw', $path) or fail("打不開 $path：$!");
    my $m = (length($like) == 64 ? Digest::SHA->new(256) : Digest::MD5->new)->addfile($f)->hexdigest;
    close $f;
    return $m;
}

# what a file that is none of the known discs looks like, from its first bytes; '' for no disc at all
sub looks_like {
    my ($path) = @_;
    open(my $f, '<:raw', $path) or return '打不開這個檔';
    my $b = '';
    read($f, $b, 4 << 20);
    close $f;
    return '壓縮過的映像（.cso）。請先還原成原本的 .iso' if $b =~ /^CISO/;
    return '壓縮過的映像（.chd）。請先還原成原本的 .bin 或 .iso' if $b =~ /^MComprHD/;
    return '壓縮檔。請先解壓縮' if $b =~ /^(?:PK\x03\x04|7z\xBC\xAF|Rar!)/;
    if (substr($b, 0, 32) =~ /SEGA SEGASATURN/) {
        my $id = substr($b, index($b, 'SEGA SEGASATURN') + 32, 16);
        $id =~ s/[^\x21-\x7E]+/ /g;
        return "Saturn 光碟（$id），但不是需要的那一份映像。要 T-9527G v1.400 的 Track 1（Redump 格式）";
    }
    return "PSP 光碟（$1），但不是需要的那一份映像。要美版 ULUS-10277 未修改的 .iso" if $b =~ /(U[LC][A-Z]{2}-?\d{5})/;
    return "PS1 光碟（$1），但不是需要的那一份。要的是 SOTN Ultimate v1.5 英文版，而且只能用 PS1 美版原片（SLUS-00067）來做，其他地區的版本做不出來" if $b =~ /(S[LC][A-Z]{2}[_-]\d{3}\.?\d{2})/;
    return '';
}

sub u32 { return unpack('V', substr($_[0], $_[1], 4)) }

# ---------------------------------------------------------------- the title's picture (zh_title_art.py)
sub halo {
    my ($dots, $mask, $w, $h, $x0, $y0, $num, $den) = @_;
    for my $y (($y0 > 2 ? $y0 - 2 : 0) .. ($y0 + $h + 1 < $H ? $y0 + $h + 1 : $H - 1)) {
        for my $x (($x0 > 2 ? $x0 - 2 : 0) .. ($x0 + $w + 1 < $W ? $x0 + $w + 1 : $W - 1)) {
            my $e = 0;
            for my $j ($y - $y0 - 2 .. $y - $y0 + 2) {
                next if $j < 0 || $j >= $h;
                for my $i ($x - $x0 - 2 .. $x - $x0 + 2) {
                    next if $i < 0 || $i >= $w;
                    my $m = $mask->[$j * $w + $i];
                    $e = $m if $m > $e;
                }
            }
            next unless $e;
            my $o = ($y * $W + $x) * 3;
            $dots->[$o + $_] = $dots->[$o + $_] * ($den - $num * $e) / $den for 0 .. 2;
        }
    }
}

sub lay {
    my ($dots, $mask, $w, $h, $x0, $y0, $col) = @_;    # col: 3 numbers a row
    for my $y (0 .. $h - 1) {
        for my $x (0 .. $w - 1) {
            my $m = $mask->[$y * $w + $x] or next;
            my $o = (($y0 + $y) * $W + $x0 + $x) * 3;
            $dots->[$o + $_] = ($dots->[$o + $_] * (15 - $m) + $col->[$y * 3 + $_] * $m + 7) / 15 for 0 .. 2;
        }
    }
}

sub title_picture {
    my ($rec, $ss, $psp) = @_;
    my $p = 0;
    my $take = sub { my ($t, $n, $size) = @_; my @v = unpack("$t$n", substr($rec, $p, $n * $size)); $p += $n * $size; return @v };
    my ($cx, $dx, $cy, $dy, $edge, $fade, $lba, $ft_at) = $take->('V', 8, 4);
    my @lut = $take->('C', 3 * 5 * 17, 1);
    my @from = $take->('v', 4, 2);
    my @to = $take->('v', 4, 2);
    my @cut = $take->('v', 8, 2);    # two pieces of the logo that are left out: x0, y0, x1, y1 each
    my @tab = $take->('C', 2 * 32 * 3, 1);
    my ($nr) = $take->('v', 1, 2);
    my @red = $take->('v', 2 * $nr, 2);
    my @masks;
    for my $k (0 .. 2) {
        my ($x, $y, $w, $h) = $take->('v', 4, 2);
        my @col = $k < 2 ? $take->('C', 3 * $h, 1) : (248) x (3 * $h);
        push @masks, [[$take->('C', $w * $h, 1)], $w, $h, $x, $y, \@col];
    }
    my @pal = $take->('v', 256, 2);
    my @column = $take->('C', 32, 1);
    # the painting: OMAKE/24/DX02.BMP
    my ($bw, $bh) = (576, 768);
    my $bmp = '';
    for my $i (0 .. (54 + $bw * $bh * 3 + 2047) / 2048 - 1) {
        seek($ss, ($lba + $i) * $SECTOR + 16, 0);
        read($ss, my $s, 2048) == 2048 or fail('讀 Saturn 映像時出錯。');
        $bmp .= $s;
    }
    fail('Saturn 映像裡的圖不對。') unless substr($bmp, 0, 2) eq 'BM';
    my (@dots, @cols);
    for my $x (0 .. $edge - 1) {
        $cols[$x] = [map { 3 * (($cx + (8 * $x + 2 * $_ + 1) * $dx) >> 16) } 0 .. 3];
    }
    for my $y (0 .. $H - 1) {
        my @rows = map { 54 + ($bh - 1 - (($cy + (8 * $y + 2 * $_ + 1) * $dy) >> 16)) * $bw * 3 } 0 .. 3;
        for my $x (0 .. $edge - 1) {
            my ($r, $g, $b) = (0, 0, 0);
            for my $o (@rows) {
                for my $c (@{ $cols[$x] }) {
                    my ($vb, $vg, $vr) = unpack('C3', substr($bmp, $o + $c, 3));
                    $r += $vr; $g += $vg; $b += $vb;
                }
            }
            my ($a, $f2, $n) = ($x >> 7, $x & 127, $edge - $x);
            my $c = 0;
            for my $z ($r, $g, $b) {
                my $v = ($z + 8) >> 4;
                my ($k, $f) = ($v >> 4, $v & 15);
                my $q = ($c * 5 + $a) * 17 + $k;
                $v = (($lut[$q] * (16 - $f) + $lut[$q + 1] * $f) * (128 - $f2)
                    + ($lut[$q + 17] * (16 - $f) + $lut[$q + 18] * $f) * $f2 + 1024) >> 11;
                $v = $v * $n / $fade if $n < $fade;
                push @dots, $v;
                $c++;
            }
        }
        push @dots, (0) x (3 * ($W - $edge));
    }
    # the Japanese logo: hdbin/f_title0.bin
    seek($psp, $ft_at, 0);
    read($psp, my $ft, 32 * 8192) == 32 * 8192 or fail('讀 PSP 映像時出錯。');
    my %where;
    $where{ $column[$_] . ',' . (($_ << 6) & 128) } = $_ * 8192 for 0 .. 31;
    my @logo = map { my $y = $_; join('', map { substr($ft, $where{ (8 + $_) . ',0' } + $y * 64, 64) } 0 .. 7) } 0 .. 99;
    my @clut = unpack('v256', join('', map { substr($ft, $where{"$_,128"} + 112 * 64, 64) } 0 .. 7));
    my @rule;
    for my $t (0, 1) {
        for my $c (@clut) {
            my $m = $c & 31;
            for my $v ($c >> 5 & 31, $c >> 10 & 31) { $m = $v if $v > $m }
            push @{ $rule[$t] }, [@tab[($t * 32 + $m) * 3 .. ($t * 32 + $m) * 3 + 2]];
        }
    }
    my ($sx, $sy, $sw, $sh) = @from;
    my ($x0, $y0, $w, $h) = @to;
    my (@alpha, @colour);
    for my $y (0 .. $h - 1) {
        my @lines;
        for my $j (0 .. 3) {
            my $v = $sy + (8 * $y + 2 * $j + 1) * $sh / (8 * $h);
            my $first = 0;
            for my $e (0 .. $nr - 1) { $first = $red[2 * $e + 1] if $red[2 * $e] <= $v }
            push @lines, [$v, $first];
        }
        for my $x (0 .. $w - 1) {
            my ($a, $r, $g, $b) = (0, 0, 0, 0);
            for my $l (@lines) {
                my ($v, $first) = @$l;
                for my $i (0 .. 3) {
                    my $u = $sx + (8 * $x + 2 * $i + 1) * $sw / (8 * $w);
                    my $n = ord(substr($logo[$v], $u, 1));
                    next if !$clut[$n] || ($cut[0] <= $u && $u < $cut[2] && $cut[1] <= $v && $v < $cut[3])
                        || ($cut[4] <= $u && $u < $cut[6] && $cut[5] <= $v && $v < $cut[7]);
                    my $t = $rule[$u >= $first ? 1 : 0][$n];
                    $a++; $r += $t->[0]; $g += $t->[1]; $b += $t->[2];
                }
            }
            push @alpha, $a;
            push @colour, $r, $g, $b;
        }
    }
    halo(\@dots, \@alpha, $w, $h, $x0, $y0, 3, 80);
    for my $y (0 .. $h - 1) {
        for my $x (0 .. $w - 1) {
            my $a = $alpha[$y * $w + $x] or next;
            my $o = (($y0 + $y) * $W + $x0 + $x) * 3;
            $dots[$o + $_] = ($dots[$o + $_] * (16 - $a) + $colour[($y * $w + $x) * 3 + $_] + 8) >> 4 for 0 .. 2;
        }
    }
    # our text
    halo(\@dots, @{ $masks[0] }[0 .. 4], 3, 75);
    lay(\@dots, @$_) for @masks;
    # the 256 colours
    my @p5 = map { [$_ & 31, $_ >> 5 & 31, $_ >> 10 & 31] } @pal;
    my (%near, $out);
    $out = '';
    for (my $o = 0; $o < @dots; $o += 3) {
        my ($r, $g, $b) = (($dots[$o] * 31 + 127) / 255, ($dots[$o + 1] * 31 + 127) / 255, ($dots[$o + 2] * 31 + 127) / 255);
        my $k = $r | $g << 5 | $b << 10;
        my $n = $near{$k};
        if (!defined $n) {
            my $best = 1 << 30;
            for my $i (0 .. 255) {
                my $q = $p5[$i];
                my $e = ($q->[0] - $r) * ($q->[0] - $r) + ($q->[1] - $g) * ($q->[1] - $g) + ($q->[2] - $b) * ($q->[2] - $b);
                if ($e < $best) { $best = $e; $n = $i }
            }
            $near{$k} = $n;
        }
        $out .= chr($n);
    }
    return $out . pack('v256', map { $_ || 0x8000 } @pal);
}

# ---------------------------------------------------------------- the PSP Maria's plate (zh_mar2_hud.py)
sub plate_picture {
    my ($rec, $psp) = @_;
    my ($from, $size, $x0, $y0, $x1, $y1, $ink, $navy, $px, $py, $pw, $ph) = unpack('V2 v10', $rec);
    seek($psp, $from, 0);
    read($psp, my $s, $size) == $size or fail('讀 PSP 映像時出錯。');
    # unpacked: 128 x 128 dots, a half-byte each
    my @half = map { $_ >> 4, $_ & 15 } unpack('C*', $s);
    my @dot;
    my $i = 16;
    while (1) {
        my $op = $half[$i++];
        last if $op == 15;
        if ($op >= 7) {    # the dictionary's: an op with its number
            my $w = ($op - 7) * 2;
            my ($k, $v) = @half[$w, $w + 1];
            push @dot, $k == 6 ? (0) x ($v + 3) : ($v) x $k;
        }
        elsif ($op == 0) { push @dot, (0) x ($half[$i] * 16 + $half[$i + 1] + 19); $i += 2 }
        elsif ($op == 1) { push @dot, $half[$i++] }
        elsif ($op == 2) { push @dot, ($half[$i++]) x 2 }
        elsif ($op == 5) { push @dot, ($half[$i]) x ($half[$i + 1] + 3); $i += 2 }
        elsif ($op == 6) { push @dot, (0) x ($half[$i++] + 3) }
        else { push @dot, @half[$i .. $i + $op - 2]; $i += $op - 1 }    # 3: two dots, 4: three
    }
    my $n = 128 * 128;
    fail('PSP 映像裡的圖不對。') unless @dot == $n;
    # the name taken off, ours put on
    for my $y ($y0 .. $y1) {
        for my $x ($x0 .. $x1) { $dot[$y * 128 + $x] = $navy if $dot[$y * 128 + $x] == $ink }
    }
    my @name = unpack('C*', substr($rec, 28));
    for my $y (0 .. $ph - 1) {
        for my $x (0 .. $pw - 1) { $dot[($py + $y) * 128 + $px + $x] = $ink if $name[$y * $pw + $x] }
    }
    # packed again; 256 + an op and its number: one half-byte if the dictionary has it
    my (@out, @count);
    $i = 0;
    while ($i < $n) {
        my ($v, $r) = ($dot[$i], 1);
        $r++ while $i + $r < $n && $dot[$i + $r] == $v;
        while ($r >= 2) {
            my $c = 2;
            if ($v == 0 && $r >= 19) {
                $c = $r < 274 ? $r : 274;
                push @out, 0, ($c - 19) >> 4, ($c - 19) & 15;
            }
            elsif ($r >= 3) {
                $c = $r < 18 ? $r : 18;
                if ($v) { push @out, 5, $v, $c - 3 }
                else { push @out, 256 + 96 + $c - 3; $count[96 + $c - 3]++ }
            }
            else { push @out, 256 + 32 + $v; $count[32 + $v]++ }
            $i += $c;
            $r -= $c;
        }
        next if $r == 0;
        my $j = $i;
        $i++ while $i < $n && !($i + 1 < $n && $dot[$i + 1] == $dot[$i]);
        for (; $i - $j >= 3; $j += 3) { push @out, 4, @dot[$j .. $j + 2] }
        if ($i - $j == 2) { push @out, 3, @dot[$j, $j + 1] }
        elsif ($i - $j == 1) { push @out, 256 + 16 + $dot[$j]; $count[16 + $dot[$j]]++ }
    }
    my (@word, @short);
    for my $k (0 .. 7) {    # the eight used most; of as many, the lower number
        my $best = 0;
        for my $d (1 .. 127) { $best = $d if ($count[$d] || 0) > ($count[$best] || 0) }
        $word[$k] = $best;
        $short[$best] = 7 + $k if $best;
        $count[$best] = 0;
    }
    @half = map { $_ >> 4, $_ & 15 } @word;
    for my $t (@out) { push @half, $t < 16 ? $t : $short[$t - 256] ? $short[$t - 256] : ($t - 256 >> 4, $t & 15) }
    push @half, 15;
    push @half, 0 while @half % 8;
    return pack('C*', map { $half[2 * $_] << 4 | $half[2 * $_ + 1] } 0 .. @half / 2 - 1);
}

# ---------------------------------------------------------------- a Mode 2 Form 1 sector's checksums
my (@EDC, @ECC_F, @ECC_B);
for my $i (0 .. 255) {
    my $e = $i;
    $e = $e & 1 ? ($e >> 1) ^ 0xD8018001 : $e >> 1 for 1 .. 8;
    $EDC[$i] = $e;
    my $j = (($i << 1) ^ ($i & 0x80 ? 0x11D : 0)) & 0xFF;
    $ECC_F[$i] = $j;
    $ECC_B[$i ^ $j] = $i;
}

sub parity {
    my ($s, $major, $minor, $mult, $inc, $dest) = @_;
    my $size = $major * $minor;
    for my $m (0 .. $major - 1) {
        my $i = ($m >> 1) * $mult + ($m & 1);
        my ($a, $b) = (0, 0);
        for (1 .. $minor) {
            my $t = $s->[$i];
            $i += $inc;
            $i -= $size if $i >= $size;
            $a = $ECC_F[$a ^ $t];
            $b ^= $t;
        }
        $a = $ECC_B[$ECC_F[$a] ^ $b];
        $s->[$dest + $m] = $a;
        $s->[$dest + $m + $major] = $a ^ $b;
    }
}

sub finish_sector {
    my ($sector) = @_;
    my $e = 0;
    $e = ($e >> 8) ^ $EDC[($e ^ $_) & 0xFF] for unpack('C*', substr($sector, 16, 2056));
    substr($sector, 2072, 4) = pack('V', $e);
    my @s = ((0) x 4, unpack('C*', substr($sector, 16)));    # from byte 12, the header as 0
    parity(\@s, 86, 24, 2, 86, 2064);
    parity(\@s, 52, 43, 86, 88, 2236);
    substr($sector, 2076) = pack('C*', @s[2064 .. 2339]);
    return $sector;
}

# ---------------------------------------------------------------- the work
fail('這個 Perl 是 32 位元的，不能用。請換 64 位元的 Perl。') if length(pack('J', 0)) < 8;
my $here = dirname(File::Spec->rel2abs($0));
my $dir = @ARGV ? $ARGV[0] : $here;
fail("找不到資料夾：$dir") unless -d $dir;
my ($dat) = grep { -f $_ } (File::Spec->catfile($here, $DAT), File::Spec->catfile($dir, $DAT));
fail("找不到補丁檔 $DAT。", '請把它和這支程式放在同一個資料夾。') unless defined $dat;
open(my $d, '<:raw', $dat) or fail("打不開 $dat：$!");
my $data = do { local $/; <$d> };
close $d;
fail("$DAT 不完整或損壞，請重新下載。") unless length($data) > 52 && substr($data, 0, 8) eq 'SZTW0003';
my ($nrec, $nplate, $nfix, $nops, $nlit) = unpack('V5', substr($data, 32, 20));
fail("$DAT 不完整或損壞，請重新下載。") unless length($data) == 52 + $nrec + $nplate + $nfix + $nops + $nlit;

say_("資料夾：$dir");
say_('辨認映像中，請稍候。');
say_('');
opendir(my $dh, $dir) or fail("打不開資料夾 $dir：$!");
my @names = sort grep { -f File::Spec->catfile($dir, $_) } readdir $dh;
closedir $dh;
my (%have, @other);
for my $name (@names) {
    next if $name eq $DAT || $name =~ /\.part$/;
    my $path = File::Spec->catfile($dir, $name);
    my $n = -s $path;
    next if $n < 1 << 20;
    my @same = grep { $_->[1] == $n } @KNOWN;
    my ($hit, $why);
    if (@same) {
        my $m = hash_file($path, $same[0][2]);
        ($hit) = grep { $_->[2] eq $m } @same;
        $why = "大小和「$same[0][3]」一樣，但內容不同：檔案被改過或損壞了" unless $hit;
    }
    if ($hit) {
        say_("  $name");
        say_("    是「$hit->[3]」。" . ($WHY{ $hit->[0] } || '可以用。'));
        $have{ $hit->[0] } ||= $path;
        next;
    }
    $why ||= looks_like($path);
    if (length $why) { say_("  $name"); say_("    $why。") }
}
my $out = File::Spec->catfile($dir, $OUT);
if ($have{done}) { say_(''); say_('成品已經做好了，不用再做一次。'); exit 0 }
my @missing = grep { !$have{ $_->[0] } } @NEED;
fail('還缺這些：', (map { "  - $_->[1]" } @missing), '請把它們放到同一個資料夾再執行一次。檔名不限。') if @missing;
fail("資料夾裡已經有 $OUT，但不是正確的成品。", '請先把它改名或移走，再執行一次。') if -e $out;

say_('');
say_('三片都對。取出圖片，合成標題畫面和瑪莉亞的狀態列。');
my %f;
for my $k (qw(base ss psp)) { open($f{$k}, '<:raw', $have{$k}) or fail("打不開 $have{$k}：$!") }
my $title = title_picture(substr($data, 52, $nrec), $f{ss}, $f{psp});
my $plate = plate_picture(substr($data, 52 + $nrec, $nplate), $f{psp});

say_('做出光碟。');
my $part = "$out.part";
open(my $o, '+>:raw', $part) or fail("不能寫入 $part：$!");
my $stop = sub { close $o; unlink $part; fail(@_) };
my $p = 52 + $nrec + $nplate + $nfix;
my $pend = $p + $nops;
my $lit = $pend;
my @end = (0) x 6;
my $vint = sub {
    my ($v, $s) = (0, 0);
    while (1) {
        my $c = ord(substr($data, $p++, 1));
        $v |= ($c & 127) << $s;
        return $v if $c < 128;
        $s += 7;
    }
};
while ($p < $pend) {
    my $t = $vint->();
    my ($n, $kind) = ($t >> 3, $t & 7);
    if ($kind == 4) {
        my $c = substr($data, $p++, 1);
        print $o $c x $n or $stop->("寫入失敗：$!");
        next;
    }
    my $z = $vint->();
    my $at = $end[$kind] + ($z & 1 ? -(($z + 1) >> 1) : $z >> 1);
    $end[$kind] = $at + $n;
    if ($kind == 2) { print $o substr($title, $at, $n) or $stop->("寫入失敗：$!") }
    elsif ($kind == 3) { print $o substr($data, $lit + $at, $n) or $stop->("寫入失敗：$!") }
    elsif ($kind == 5) { print $o substr($plate, $at, $n) or $stop->("寫入失敗：$!") }
    else {
        my $s = $f{ $kind ? 'psp' : 'base' };
        seek($s, $at, 0);
        while ($n) {
            my $k = $n < 1 << 20 ? $n : 1 << 20;
            read($s, my $b, $k) == $k or $stop->('讀映像時出錯。');
            print $o $b or $stop->("寫入失敗：$!");
            $n -= $k;
        }
    }
}
for my $s (unpack('V*', substr($data, 52 + $nrec + $nplate, $nfix))) {
    seek($o, $s * $SECTOR, 0);
    read($o, my $b, $SECTOR) == $SECTOR or $stop->('讀成品時出錯。');
    seek($o, $s * $SECTOR, 0);
    print $o finish_sector($b) or $stop->("寫入失敗：$!");
}
close($o) or do { unlink $part; fail("寫入失敗：$!", '請確認硬碟還有 1 GB 以上的空間。') };

say_('核對成品。');
my $got = hash_file($part, $SHA256);
if ($got ne $SHA256) { unlink $part; fail('成品的檢查碼不對，已經刪掉。', "應該是 $SHA256", "做出來 $got", '請重新下載補丁再試一次；還是不行，請回報這兩行。') }
rename($part, $out) or fail("不能改名 $part：$!");
(my $cue = $out) =~ s/\.bin$/.cue/;
if (!-e $cue) {
    open(my $c, '>:raw', $cue) or fail("不能寫入 $cue：$!");
    print $c "FILE \"$OUT\" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n";
    close $c;
}
say_('');
say_('做好了，內容核對無誤。');
say_("  $out");
say_("  SHA-256 $got");
say_('用模擬器開同一個資料夾裡的 .cue。');
