<?php
/**
 * API endpoint: POST /api/delete.php
 * Elimina definitivamente uno o più file audio dalla libreria.
 *
 * Operazione distruttiva: richiede conferma esplicita lato client.
 * I file vengono eliminati con unlink(); nessun comando shell, nessun
 * subprocess Python.
 *
 * JSON body:
 *   - paths: array di stringhe, percorsi dei file da eliminare
 *
 * Risposta:
 *   { success: true/false, deleted: [{path, name}], errors: [{path, name, error}],
 *     summary: {total, deleted, failed} }
 *
 * I percorsi restituiti usano sempre il basename del file, mai percorsi
 * assoluti del server.
 */

require_once __DIR__ . '/bootstrap.php';

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    http_response_code(405);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode(['success' => false, 'error' => 'Method not allowed']);
    exit;
}

$input = json_decode(file_get_contents('php://input'), true);
if (!is_array($input)) {
    json_out(['success' => false, 'error' => 'Invalid JSON body'], 400);
}

$paths = $input['paths'] ?? null;
if (!is_array($paths) || empty($paths)) {
    json_out(['success' => false, 'error' => 'No paths specified'], 400);
}

// Limite ragionevole per evitare richieste eccessivamente grandi.
$maxPaths = 100;
if (count($paths) > $maxPaths) {
    json_out(['success' => false, 'error' => 'Too many paths (max ' . $maxPaths . ')'], 400);
}

// Estensioni audio supportate dalla libreria.
$allowedExtensions = ['.mp3', '.flac', '.m4a', '.opus'];

$deleted = [];
$errors  = [];
$seen    = [];

foreach ($paths as $rawPath) {
    if (!is_string($rawPath) || $rawPath === '') {
        $errors[] = [
            'path'  => 'unknown',
            'name'  => 'unknown',
            'error' => 'Invalid path',
        ];
        continue;
    }

    // Rifiuta duplicati nella stessa richiesta.
    $normalized = strtolower(trim($rawPath));
    if (isset($seen[$normalized])) {
        $errors[] = [
            'path'   => basename($rawPath),
            'name'   => basename($rawPath),
            'original' => $rawPath,
            'error'  => 'Duplicate path',
        ];
        continue;
    }
    $seen[$normalized] = true;

    // Estensione supportata?
    $ext = strtolower(strrchr($rawPath, '.'));
    if ($ext === false || !in_array($ext, $allowedExtensions, true)) {
        $errors[] = [
            'path'   => basename($rawPath),
            'name'   => basename($rawPath),
            'original' => $rawPath,
            'error'  => 'Unsupported file type',
        ];
        continue;
    }

    // Rifiuta symlink sul path originale.
    if (is_link($rawPath)) {
        $errors[] = [
            'path'   => basename($rawPath),
            'name'   => basename($rawPath),
            'original' => $rawPath,
            'error'  => 'Symlinks are not allowed',
        ];
        continue;
    }

    // Verifica appartenenza a root autorizzata e risoluzione reale.
    $real = resolve_in_library($rawPath);
    if ($real === null || !is_file($real)) {
        $errors[] = [
            'path'   => basename($rawPath),
            'name'   => basename($rawPath),
            'original' => $rawPath,
            'error'  => 'Invalid audio file',
        ];
        continue;
    }

    // Verifica directory genitore reale dentro una root autorizzata.
    $parent = dirname($real);
    $parentInRoot = false;
    foreach (music_roots() as $root) {
        $rootReal = realpath($root['path']);
        if ($rootReal !== false && music_path_in_root($rootReal, $parent)) {
            $parentInRoot = true;
            break;
        }
    }
    if (!$parentInRoot) {
        $errors[] = [
            'path'   => basename($rawPath),
            'name'   => basename($rawPath),
            'original' => $rawPath,
            'error'  => 'Parent folder outside library',
        ];
        continue;
    }

    // Eliminazione con gestione errori individuale.
    try {
        if (!@unlink($rawPath)) {
            $error = error_get_last();
            $msg   = $error !== false ? $error['message'] : 'Unable to delete file';
            $errors[] = [
                'path'   => basename($rawPath),
                'name'   => basename($rawPath),
                'original' => $rawPath,
                'error'  => $msg,
            ];
            continue;
        }
        $deleted[] = [
            'path'   => basename($rawPath),
            'name'   => basename($rawPath),
            'original' => $rawPath,
        ];
    } catch (Throwable $e) {
        $errors[] = [
            'path'   => basename($rawPath),
            'name'   => basename($rawPath),
            'original' => $rawPath,
            'error'  => 'Unexpected error',
        ];
    }
}

json_out([
    'success'   => empty($errors),
    'deleted'   => $deleted,
    'errors'    => $errors,
    'summary'   => [
        'total'  => count($paths),
        'deleted'=> count($deleted),
        'failed' => count($errors),
    ],
]);
