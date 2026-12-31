<?php
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Route;

// Semua panggilan API dilakukan dari sisi server Laravel
function api(string $method, string $path, array $data = []): array {
    try {
        $res = Http::baseUrl(env('BACKEND_API_URL'))->timeout(20)->acceptJson()->$method($path, $data);
    } catch (ConnectionException $e) {
        return [null, 'Backend tidak tersedia. Coba lagi nanti.'];
    }
    if ($res->successful()) return [$res->json(), null];
    $d = $res->json('detail');
    return [null, "Galat {$res->status()}: ".(is_string($d) ? $d : 'data tidak valid')];
}

function page(string $page, string $path, array $query = []) {
    [$data, $error] = api('get', $path, $query);
    return view('app', ['page' => $page, 'data' => $data ?? [], 'error' => $error]);
}

function done(array $result, string $ok) {
    return back()->with($result[1] ? 'fail' : 'ok', $result[1] ?? $ok);
}

Route::get('/', function (Request $r) {
    return page('books', '/books', ['skip' => max(0, (int) $r->query('skip')), 'limit' => 10]);
});
Route::post('/books', fn (Request $r) => done(api('post', '/books', $r->except('_token')), 'Buku ditambahkan'));
Route::put('/books/{id}', fn (Request $r, int $id) => done(api('put', "/books/$id", $r->except('_token', '_method')), 'Buku diperbarui'));
Route::delete('/books/{id}', fn (int $id) => done(api('delete', "/books/$id"), 'Buku dihapus'));
Route::get('/transaksi', fn () => page('trx', '/books', ['limit' => 100]));
Route::post('/transaksi', fn (Request $r) => done(api('post', '/transactions', [
    'book_id' => (int) $r->book_id, 'jumlah' => (int) $r->jumlah]), 'Transaksi dikirim'));
Route::get('/transaksi/data', function () {
    [$data, $error] = api('get', '/transactions', ['limit' => 20]);
    return response()->json(['data' => $data, 'error' => $error]);
});
Route::get('/laporan', fn () => page('report', '/reports/ringkasan'));
