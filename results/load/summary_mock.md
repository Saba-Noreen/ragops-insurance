| mode | replicas | users | requests | rps | avg_ms | p50_ms | p95_ms | p99_ms | error_pct | cpu_total_pct | mem_total_mib | top_cpu_container | top_cpu_pct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mock | 1 | 1 | 48 | 0.56 | 777 | 840 | 1100 | 1100 | 0.0 | 87.3 | 1486 | ragops-insurance-cadvisor-1 | 27.8 |
| mock | 1 | 10 | 454 | 5.13 | 957 | 970 | 1500 | 2200 | 0.0 | 213.0 | 1509 | ragops-insurance-embedding-1 | 92.0 |
| mock | 1 | 25 | 894 | 10.09 | 1438 | 1300 | 2300 | 6600 | 0.0 | 352.9 | 1573 | ragops-insurance-embedding-1 | 178.1 |
| mock | 1 | 50 | 1072 | 12.09 | 2989 | 3000 | 3900 | 4600 | 0.0 | 457.2 | 1640 | ragops-insurance-embedding-1 | 239.7 |
| mock | 1 | 100 | 1526 | 26.26 | 2341 | 530 | 8900 | 14000 | 69.3 | 421.3 | 2557 | ragops-insurance-embedding-1 | 211.3 |
| mock | 2 | 1 | 49 | 0.56 | 748 | 810 | 1100 | 1100 | 0.0 | 110.6 | 2350 | ragops-insurance-cadvisor-1 | 32.7 |
| mock | 2 | 10 | 479 | 5.42 | 841 | 900 | 1200 | 1300 | 0.0 | 263.0 | 2378 | ragops-insurance-embedding-1 | 57.9 |
| mock | 2 | 25 | 1096 | 12.49 | 987 | 1000 | 1400 | 1600 | 0.0 | 344.1 | 2393 | ragops-insurance-embedding-1 | 83.7 |
| mock | 2 | 50 | 1474 | 16.72 | 1892 | 1800 | 3100 | 3700 | 0.0 | 519.7 | 2454 | ragops-insurance-embedding-2 | 133.7 |
| mock | 2 | 100 | 864 | 14.02 | 5354 | 5500 | 8000 | 9300 | 0.0 | 570.7 | 3342 | ragops-insurance-embedding-2 | 133.2 |
| mock | 4 | 10 | 447 | 5.09 | 951 | 940 | 1700 | 2800 | 0.0 | 317.2 | 4690 | ragops-insurance-embedding-2 | 41.9 |
| mock | 4 | 50 | 1177 | 13.4 | 2598 | 2400 | 4900 | 7500 | 0.0 | 602.4 | 4767 | ragops-insurance-embedding-3 | 68.0 |