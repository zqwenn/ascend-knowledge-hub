create extension if not exists pg_cron;
select cron.schedule('akh-refresh', '*/15 * * * *', 'select hub.refresh()');
