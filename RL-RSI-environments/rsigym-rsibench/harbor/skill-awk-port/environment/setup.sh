mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/legacy /home/user/port
mkdir -p /home/user/legacy/weeks
cd /home/user/legacy
cat > waste.awk <<'AWK'
# Weekly waste report. Usage: awk -f waste.awk week.txt
# Lines: shop;day;product;pieces;price
BEGIN { FS = ";" }

{ sub(/\r$/, "") }
/^[ \t]*$/ || /^#/ { next }
$1 == "shop" { next }
NF != 5 { skipped++; next }

{
    shop = toupper($1)
    gsub(/ /, "", shop)
    product = tolower($3)
    pieces = $4 + 0
    if ($5 != "") price[product] = $5 + 0
    value = pieces * price[product]
    if (!(shop in total)) order[++shops] = shop
    total[shop] += value
    sum += value
    count[shop, product] += pieces
    if (count[shop, product] > most[shop]) {
        most[shop] = count[shop, product]
        top[shop] = product
    }
}

END {
    for (i = 2; i <= shops; i++) {
        s = order[i]
        for (j = i - 1; j >= 1 && total[order[j]] < total[s]; j--) order[j + 1] = order[j]
        order[j + 1] = s
    }
    printf "%-6s %10s %6s  %s\n", "shop", "value", "share", "most wasted"
    for (i = 1; i <= shops; i++) {
        s = order[i]
        printf "%-6s %10.2f %5.1f%%  %s\n", s, total[s], (sum ? 100 * total[s] / sum : 0), ((s in top) ? substr(top[s], 1, 14) : "-")
    }
    printf "%-6s %10.2f\n", "all", sum
    if (skipped) printf "%d lines skipped\n", skipped
}
AWK
cat > weeks/2027-w08.txt <<'TXT'
shop;day;product;pieces;price
N2;mon;Rye loaf;12;3.40
N2;tue;Plain bun;31;0.35
S1;mon;Plain bun;18;0.35
S1;wed;Rye loaf;4;
E7;thu;Poppy roll;9;0.60
E7;fri;rye loaf;2;
N2;sat;Poppy roll;6;
TXT
printf 'shop;day;product;pieces;price\r\n# N2 closed on Monday\r\nn2;tue;Rye loaf;7;3.50\r\nn 2;wed;plain bun;22 pcs;0.35\r\ns1;tue;Plain bun;40;\r\ns1;wed;Plain bun;-36;\r\ns1;wed;Poppy roll;11;0,60\r\n\r\ne7;tue;Cheese stick with seeds;5;1.90\r\ne7;wed;Rye loaf;3\r\ne7;thu;Rye loaf;3;;\r\nshop;day;product;pieces;price\r\nw4;fri;Rye loaf;about 4;\r\nw4;sat;poppy roll; 6;.65' > weeks/2027-w09.txt
