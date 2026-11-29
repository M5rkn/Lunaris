const express = require('express');
const path = require('path');

const app = express();
const PORT = process.env.PORT || 3000;

// На хостинге (Vercel) у всех файлов одинаковая дата изменения, поэтому
// стандартный ETag (размер + дата) не меняется, если новый файл того же размера,
// и браузер продолжает показывать старую версию. Отключаем ETag и Last-Modified
// и просим браузер всегда загружать файлы заново.
app.set('etag', false);

const noCache = (res) => {
    res.set('Cache-Control', 'no-cache, no-store, must-revalidate');
};

const fileOptions = {
    etag: false,
    lastModified: false,
    setHeaders: noCache,
};

// Раздаём статические файлы из текущей директории
app.use(express.static(__dirname, fileOptions));

// Главный маршрут - index.html
app.get('/', (req, res) => {
    noCache(res);
    res.sendFile(path.join(__dirname, 'index.html'), { lastModified: false });
});

// Маршрут для projects.html
app.get('/projects.html', (req, res) => {
    noCache(res);
    res.sendFile(path.join(__dirname, 'projects.html'), { lastModified: false });
});

// Запуск сервера
app.listen(PORT, () => {
    console.log(`🚀 Server is running on port ${PORT}`);
    console.log(`📍 Local: http://localhost:${PORT}`);
});
