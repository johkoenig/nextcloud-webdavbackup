<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

/**
 * Checks a Clover XML report against the blocking coverage floor (EG-COD-51).
 *
 * Usage: php .github/workflows/tools/check-coverage-floor.php <clover.xml> [floor-percent]
 */
if ($argc < 2 || $argc > 3) {
    fwrite(STDERR, "usage: php .github/workflows/tools/check-coverage-floor.php <clover.xml> [floor-percent]\n");
    exit(2);
}

$file = $argv[1];
$floor = isset($argv[2]) ? (float) $argv[2] : 80.0;

$xml = simplexml_load_file($file);
if ($xml === false) {
    fwrite(STDERR, "cannot parse clover report: {$file}\n");
    exit(2);
}

$metrics = $xml->project->metrics;
$statements = (int) $metrics['statements'];
$covered = (int) $metrics['coveredstatements'];

if ($statements === 0) {
    fwrite(STDERR, "no coverable statements found in {$file}\n");
    exit(1);
}

$percent = $covered / $statements * 100;
printf("coverage: %.2f%% (%d/%d statements), floor: %.2f%%\n", $percent, $covered, $statements, $floor);

if ($percent < $floor) {
    fwrite(STDERR, "coverage is below the floor of {$floor} percent\n");
    exit(1);
}
exit(0);
