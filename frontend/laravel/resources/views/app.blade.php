<!doctype html>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Toko Buku</title>
<style>body{font-family:sans-serif;max-width:900px;margin:auto;padding:16px}td,th{border:1px solid #ccc;padding:4px}table{border-collapse:collapse;width:100%}input{max-width:120px}.e{color:#b00}</style>
<h1>Toko Buku</h1>
<p><a href="/">Buku</a> | <a href="/transaksi">Transaksi</a> | <a href="/laporan">Laporan</a></p>
<p class="e">{{ $error ?? '' }} {{ session('fail') }}</p><p>{{ session('ok') }}</p>

@if($page === 'books')
<form method="post" action="/books">@csrf
  @foreach(['judul','penulis','penerbit','harga','stok'] as $f)<input name="{{ $f }}" placeholder="{{ $f }}" required>@endforeach
  <button>Tambah</button>
</form>
@foreach($data as $b)
<form id="u{{ $b['id'] }}" method="post" action="/books/{{ $b['id'] }}">@csrf @method('PUT')</form>
<form id="d{{ $b['id'] }}" method="post" action="/books/{{ $b['id'] }}">@csrf @method('DELETE')</form>
<p>#{{ $b['id'] }}
  @foreach(['judul','penulis','penerbit','harga','stok'] as $f)<input form="u{{ $b['id'] }}" name="{{ $f }}" value="{{ $b[$f] }}" title="{{ $f }}">@endforeach
  <button form="u{{ $b['id'] }}">Ubah</button> <button form="d{{ $b['id'] }}">Hapus</button></p>
@endforeach
@php $skip = max(0, (int) request('skip')); @endphp
@if($skip > 0)<a href="/?skip={{ max(0, $skip - 10) }}">Sebelumnya</a>@endif
@if(count($data) === 10)<a href="/?skip={{ $skip + 10 }}">Berikutnya</a>@endif

@elseif($page === 'trx')
<form method="post" action="/transaksi">@csrf
  <select name="book_id">@foreach($data as $b)<option value="{{ $b['id'] }}">{{ $b['judul'] }} (stok {{ $b['stok'] }})</option>@endforeach</select>
  <input type="number" name="jumlah" min="1" value="1"> <button>Beli</button>
</form>
<p id="msg" class="e"></p>
<table><thead><tr><th>ID</th><th>Buku</th><th>Jumlah</th><th>Total</th><th>Status</th></tr></thead><tbody id="rows"></tbody></table>
<script>
async function poll() {  // perbarui status setiap 2 detik
  try {
    const j = await (await fetch('/transaksi/data')).json();
    msg.textContent = j.error || '';
    if (j.data) rows.replaceChildren(...j.data.map(t => {
      const tr = document.createElement('tr');
      [t.id, t.book_id, t.jumlah, t.total_harga, t.status].forEach(v => tr.insertCell().textContent = v);
      return tr;
    }));
  } catch (e) { msg.textContent = 'Gagal memuat status'; }
  setTimeout(poll, 2000);
}
poll();
</script>

@else
<table><tr><th>Status</th><th>Jumlah</th><th>Total harga</th></tr>
@foreach($data as $x)<tr><td>{{ $x['status'] }}</td><td>{{ $x['jumlah'] }}</td><td>{{ $x['total_harga'] }}</td></tr>@endforeach
</table>
@endif
