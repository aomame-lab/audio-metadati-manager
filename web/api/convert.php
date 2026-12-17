<?php
/**
 * API endpoint: POST /api/convert.php
 * Convert one audio file using FFmpeg via the Python conversion engine.
 *
 * JSON body:
 *   - path: source audio file path (inside the library)
 *   - format: output format (mp3, flac, m4a, opus, wav)
 *   - bitrate (optional): target bitrate, e.g. "128k"
 *   - quality (optional): MP3 VBR quality, 0-9
 *   - embed_cover (optional): embed cover art, default true
 *
 * Response:
 *   { success: true, output_path: "/abs/path/file.ext", warnings: [], errors: [],
 *     metadata_transferred: bool, cover_transferred: bool }
 *   { success: false, error: "..." }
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

$path = (string) ($input['path'] ?? '');
$format = strtolower((string) ($input['format'] ?? ''));
$bitrate = (string) ($input['bitrate'] ?? '');
$quality = (string) ($input['quality'] ?? '');
$embed_cover = isset($input['embed_cover']) ? (bool) $input['embed_cover'] : true;

// Validate source path belongs to an authorized music root
$real = resolve_in_library($path);
if ($real === null || !is_file($real)) {
    json_out(['success' => false, 'error' => 'Invalid audio file'], 400);
}

// Validate output format
$allowed_formats = ['mp3', 'flac', 'm4a', 'opus', 'wav'];
if (!in_array($format, $allowed_formats, true)) {
    json_out(['success' => false, 'error' => 'Unsupported output format: ' . $format], 400);
}

// Validate bitrate if provided
if ($bitrate !== '' && !preg_match('/^\d+[kK]?$/', $bitrate)) {
    json_out(['success' => false, 'error' => 'Invalid bitrate value'], 400);
}

// Validate quality if provided (MP3 VBR: 0-9)
if ($quality !== '') {
    if (!preg_match('/^[0-9]$/', $quality)) {
        json_out(['success' => false, 'error' => 'Invalid quality value (0-9)'], 400);
    }
}

// Build output path: same folder, same stem, new extension
$dir = dirname($real);
$stem = pathinfo($real, PATHINFO_FILENAME);
$output_ext = '.' . $format;
$output_path = $dir . DIRECTORY_SEPARATOR . $stem . $output_ext;

// Collision avoidance: stem_converted_N.ext
$counter = 1;
while (file_exists($output_path)) {
    $output_path = $dir . DIRECTORY_SEPARATOR . $stem . '_converted_' . $counter . $output_ext;
    $counter++;
}

// Build options for the Python engine
$options = [];
if ($bitrate !== '') {
    $options['bitrate'] = $bitrate;
}
if ($quality !== '') {
    $options['quality'] = (int) $quality;
}
$options['embed_cover'] = $embed_cover;

// Call the Python conversion engine directly via proc_open (no shell).
// Python creates its own process group (os.setsid), so the PID returned by
// proc_get_status is also the PGID. We can signal the entire group with
// posix_kill(-$pid, SIGNAL).
$script = PROJECT_ROOT . '/python/convert.py';
$python = py_interpreter();
$options_json = json_encode($options);

$descriptors = [
    0 => ['pipe', 'r'],   // stdin
    1 => ['pipe', 'w'],   // stdout
    2 => ['pipe', 'w'],   // stderr
];

$process = proc_open(
    [$python, $script, 'convert', $real, $output_path, $options_json],
    $descriptors,
    $pipes
);

if (!is_resource($process)) {
    json_out(['success' => false, 'error' => 'Unable to start conversion engine'], 500);
}

// Close stdin immediately (not used by the Python CLI).
if (is_resource($pipes[0])) {
    fclose($pipes[0]);
}

$startTime = microtime(true);
$timeoutSeconds = 300;
$stdout = '';
$stderr = '';
$pipesOpen = [true, true];
$processTerminated = false;
$exitCode = -1;

/**
 * Send SIGTERM to the entire process group, then SIGKILL if still running.
 * The PID from proc_get_status is also the PGID because Python calls os.setsid().
 * Returns true if at least one signal was successfully delivered.
 */
function kill_process_group(&$process): bool
{
    $status = proc_get_status($process);
    $pid = $status['pid'] ?? 0;
    $signaled = false;

    if ($pid > 0 && function_exists('posix_kill')) {
        // SIGTERM to the entire process group (negative PID).
        if (@posix_kill(-$pid, SIGTERM)) {
            $signaled = true;
        }

        usleep(500000);

        $status = proc_get_status($process);
        if (($status['running'] ?? false)) {
            if (@posix_kill(-$pid, SIGKILL)) {
                $signaled = true;
            }
        }
    }

    return $signaled;
}

try {
    while ($pipesOpen[0] || $pipesOpen[1]) {
        // Check for HTTP request interruption.
        if (connection_aborted()) {
            $signaled = kill_process_group($process);
            $processTerminated = true;
            if (!$signaled) {
                // posix_kill unavailable or failed: last-resort terminate.
                proc_terminate($process);
                usleep(500000);
            }
            json_out(['success' => false, 'error' => 'Request interrupted'], 500);
        }

        // Check for overall timeout.
        if (microtime(true) - $startTime > $timeoutSeconds) {
            $signaled = kill_process_group($process);
            $processTerminated = true;
            if (!$signaled) {
                // posix_kill unavailable or failed: last-resort terminate.
                proc_terminate($process);
                usleep(500000);
            }
            json_out(['success' => false, 'error' => 'Conversion timed out'], 500);
        }

        $read = [];
        if ($pipesOpen[0]) {
            $read[] = $pipes[1];
        }
        if ($pipesOpen[1]) {
            $read[] = $pipes[2];
        }

        if (empty($read)) {
            break;
        }

        $write = null;
        $except = null;
        $n = stream_select($read, $write, $except, 10);

        if ($n === false || $n === 0) {
            continue;
        }

        foreach ($read as $pipe) {
            if ($pipe === $pipes[1] && $pipesOpen[0]) {
                $data = fread($pipe, 8192);
                if ($data === false || $data === '') {
                    $pipesOpen[0] = false;
                    fclose($pipe);
                } else {
                    $stdout .= $data;
                }
            }
            if ($pipe === $pipes[2] && $pipesOpen[1]) {
                $data = fread($pipe, 8192);
                if ($data === false || $data === '') {
                    $pipesOpen[1] = false;
                    fclose($pipe);
                } else {
                    $stderr .= $data;
                }
            }
        }
    }
} finally {
    if (is_resource($pipes[1])) {
        fclose($pipes[1]);
    }
    if (is_resource($pipes[2])) {
        fclose($pipes[2]);
    }
    if (is_resource($process)) {
        $exitCode = proc_close($process);
    }
}

if ($processTerminated || $exitCode !== 0) {
    json_out([
        'success' => false,
        'error' => 'Conversion engine failed',
        'detail' => mb_substr($stderr, 0, 400),
    ], 500);
}

$trimmed = trim($stdout);
$result = json_decode($trimmed, true);

if (!is_array($result)) {
    json_out([
        'success' => false,
        'error' => 'Invalid conversion response',
        'detail' => mb_substr($trimmed, 0, 400),
    ], 500);
}

if (!$result['success']) {
    json_out([
        'success' => false,
        'error' => $result['error'] ?? 'Conversion failed',
        'detail' => implode('; ', $result['errors'] ?? []),
    ], 500);
}

json_out([
    'success' => true,
    'output_path' => $result['output_path'] ?? $output_path,
    'warnings' => $result['warnings'] ?? [],
    'metadata_transferred' => (bool) ($result['metadata_transferred'] ?? false),
    'cover_transferred' => (bool) ($result['cover_transferred'] ?? false),
]);
