const express = require('express');
const path = require('path');

const app = express();
const PORT = process.env.PORT || 3000;
const PUBLIC_DIR = path.join(__dirname, 'public');

// На хостинге (Vercel) у всех файлов одинаковая дата изменения, поэтому
// стандартный ETag (размер + дата) не меняется, если новый файл того же размера,
// и браузер продолжает показывать старую версию. Отключаем ETag и Last-Modified
// и просим браузер всегда загружать файлы заново.
app.set('etag', false);
app.disable('x-powered-by');

const noCache = (res) => {
    res.set('Cache-Control', 'no-cache, no-store, must-revalidate');
};

const fileOptions = {
    etag: false,
    lastModified: false,
    setHeaders: noCache,
};

// Раздаём статические файлы из папки public (страницы /ru/ /en/ /de/ /uk/ собирает build.py)
// (на Vercel express.static не используется: папку public/ отдаёт CDN)
app.use(express.static(PUBLIC_DIR, fileOptions));

// Главный маршрут - index.html
app.get('/', (req, res) => {
    noCache(res);
    res.sendFile(path.join(PUBLIC_DIR, 'index.html'), { lastModified: false });
});

// Маршрут для projects.html
app.get('/projects.html', (req, res) => {
    noCache(res);
    res.sendFile(path.join(PUBLIC_DIR, 'projects.html'), { lastModified: false });
});

// Несуществующий адрес — своя страница 404 (её собирает build.py)
app.use((req, res) => {
    noCache(res);
    res.status(404).sendFile(path.join(__dirname, 'public', '404.html'), { lastModified: false }, (err) => {
        if (err && !res.headersSent) res.type('text').send('404');
    });
});

// Запуск сервера
app.listen(PORT, () => {
    console.log(`🚀 Server is running on port ${PORT}`);
    console.log(`📍 Local: http://localhost:${PORT}`);
});
