# Stage 15 — независимое зеркало ru-marketplace-mcp: отчёт о ходе работ

Дата: 2026-12-23

## Исходное состояние (проверено)

- Целевой репозиторий: `https://github.com/NEK360/ru-marketplace-mcp` (публичный).
- В нём был только стартовый коммит Arena-бота:
  - SHA: `a2ed23e8e6445d2a15ce33f15a92f7321655cd4d`
  - Автор: `arena-ai-coding-agent[bot]`
  - Содержание: один файл `README.md` (одна строка `# ru-marketplace-mcp`).
- Исходный upstream: `https://github.com/Vladimir-Human/ru-marketplace-mcp`.
  - `main` upstream = `ad73bdf87c3ba368a47b9b3ae78bde807cfb955e` (v3.1.1) — совпадает с закреплённым в BUYWISE SHA.
  - Веток: 10. Тегов: 47.
  - `LICENSE` (MIT, Copyright (c) 2026 Vladimir-Human) и `SECURITY.md` на закреплённом SHA присутствуют.

## Авторизация Git в Arena (диагностика)

- `gh` авторизован как `NEK360` через переменную окружения `GH_TOKEN` (значение не выводится).
- API показывает для обоих репозиториев `admin: true, push: true`.
- Реальный `git push origin arena/b2bc2202-ru-marketplace-mcp` выполнен успешно (exit 0) — запись через Git CLI работает.
- `git push --dry-run --mirror` показал, что `git push --mirror` **не подходит**: он принудительно перезаписал бы `main` (`forced update`) и удалил бы ветку сессии `arena/b2bc2202-ru-marketplace-mcp`. Поэтому `--mirror` не используется; публикация пойдёт явными refspec для `refs/heads/*` и `refs/tags/*`.

## Выполнено

1. Локальное зеркало создано: `git clone --mirror https://github.com/Vladimir-Human/ru-marketplace-mcp.git` → 10 веток, 47 тегов, `main` = `ad73bdf87c3ba368a47b9b3ae78bde807cfb955e`, закреплённый SHA присутствует.
2. Стартовый коммит сохранён отдельной веткой `pre-mirror-initial` (SHA `a2ed23e8e6445d2a15ce33f15a92f7321655cd4d`, проверено `git ls-remote`).

## Блокер (точка остановки)

Переименование `main` → `pre-mirror-initial` через GitHub REST API невозможно текущим токеном интеграции:

- `POST /repos/NEK360/ru-marketplace-mcp/branches/main/rename` → HTTP 403: `Resource not accessible by integration`.
- `PATCH /repos/NEK360/ru-marketplace-mcp` (`default_branch`) → HTTP 403: `Resource not accessible by integration`.

Токен интеграции Arena умеет чтение и `push`, но административные операции GitHub заблокированы. Поэтому имя `main` пока не освобождено, а обычный push upstream `main` отклоняется как non-fast-forward. Force push не выполнялся, история не удалялась.

## Что нужно сделать вручную (один шаг)

В веб-интерфейсе GitHub: открыть `NEK360/ru-marketplace-mcp` → **Settings → General → Default branch** → выбрать `pre-mirror-initial` → сохранить. После этого агент:

1. удалит ветку `main` командой `git push origin --delete main` (без force),
2. опубликует все 10 веток и 47 тегов upstream явными refspec,
3. вернёт default branch на `main`,
4. проверит: `main` = `ad73bdf…`, число веток/тегов совпадает с upstream, `pre-mirror-initial` и ветка сессии сохранены, `LICENSE` доступен.

## Результат публикации (2026-12-23, после ручного переключения default branch)

1. Пользователь в GitHub UI переключил default branch на `pre-mirror-initial` (API это подтвердил).
2. Ветка `main` удалена командой `git push origin --delete main` (без force).
3. Upstream опубликован из локального зеркала явными refspec:
   `git push <remote> 'refs/heads/*:refs/heads/*' 'refs/tags/*:refs/tags/*'` — exit 0.
   `git push --mirror` не использовался: `pre-mirror-initial` и ветка сессии сохранены, `refs/pull/*` не публиковались.

Проверка после публикации (`git ls-remote` + GitHub API):

- `main` = `ad73bdf87c3ba368a47b9b3ae78bde807cfb955e` — совпадает с upstream `main` (v3.1.1).
- Тегов: 47 (все аннотированные; в `ls-remote` каждый виден дважды — объект тега и `^{}`), совпадает с upstream.
- Веток upstream: 10; всего на remote 12 (`+ pre-mirror-initial`, `+ arena/b2bc2202-ru-marketplace-mcp`).
- `pre-mirror-initial` = `a2ed23e8e6445d2a15ce33f15a92f7321655cd4d` — стартовый коммит сохранён.
- `LICENSE` (1071 байт) и `SECURITY.md` (18047 байт) доступны на `NEK360/ru-marketplace-mcp` по ref `main`.

## Оставшийся ручной шаг — ВЫПОЛНЕН

Пользователь в GitHub UI переключил default branch на `main`. Проверка через API:
`default_branch: "main"`, `HEAD` = `ad73bdf87c3ba368a47b9b3ae78bde807cfb955e`.

## Статус

Зеркало полностью опубликовано и готово к использованию: `NEK360/ru-marketplace-mcp`
содержит всю историю, 10 веток и 47 тегов upstream, `main` = закреплённый SHA
`ad73bdf87c3ba368a47b9b3ae78bde807cfb955e`, MIT License сохранена.
Следующий шаг Stage 15 — переключение submodule в BUYWISE на это зеркало.
