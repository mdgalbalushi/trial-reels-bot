-- Trial Reels bot: free poller inside Supabase (runs every 5 minutes, no laptop, no Claude)
-- Before running: replace PASTE_GITHUB_TOKEN_HERE with your GitHub token (GH_PAT).

create extension if not exists pg_cron;
create extension if not exists pg_net;

create table if not exists public.bot_config (key text primary key, value text);
create table if not exists public.bot_seen (id text primary key, seen_at timestamptz default now());
create table if not exists public.bot_req (id bigint primary key, made_at timestamptz default now());
alter table public.bot_config enable row level security;
alter table public.bot_seen enable row level security;
alter table public.bot_req enable row level security;

insert into public.bot_config values
  ('ig_user_id', '17841402268828285'),
  ('gh_pat', 'PASTE_GITHUB_TOKEN_HERE'),
  ('repo', 'mdgalbalushi/trial-reels-bot')
on conflict (key) do update set value = excluded.value;

-- reels already handled + our own trial reels
insert into public.bot_seen (id) values ('17908810419598736'), ('17909278125575755'), ('17914010127565466'), ('17928540711428700'), ('17976525219170874'), ('17978229020933702'), ('17980159248135307'), ('17985358568904401'), ('18015960596956451'), ('18028245221869202'), ('18034262276904670'), ('18038116640851469'), ('18098386745130634'), ('18117102641179220'), ('18121648862583372'), ('18122158402761552'), ('18122447753074147'), ('18122482645981136'), ('18136521217708510'), ('18138432769732049'), ('18139261384728169'), ('18356665630270290')
on conflict do nothing;

create or replace function public.bot_dispatch(reel text) returns void
language plpgsql security definer as $$
declare pat text; repo text;
begin
  select value into pat from public.bot_config where key = 'gh_pat';
  select value into repo from public.bot_config where key = 'repo';
  perform net.http_post(
    url := 'https://api.github.com/repos/' || repo || '/actions/workflows/trial-reels.yml/dispatches',
    headers := jsonb_build_object('Authorization', 'Bearer ' || pat, 'Accept', 'application/vnd.github+json',
                                  'User-Agent', 'trial-bot', 'X-GitHub-Api-Version', '2022-11-28'),
    body := case when reel is null then '{"ref":"main"}'::jsonb
            else jsonb_build_object('ref', 'main', 'inputs', jsonb_build_object('reel', reel)) end);
end $$;

create or replace function public.bot_poll() returns void
language plpgsql security definer as $$
declare tok text; uid text; last_id bigint; m jsonb; age interval; pend text;
begin
  select value into tok from public.bot_config where key = 'ig_token';
  select value into uid from public.bot_config where key = 'ig_user_id';
  if tok is null or tok = '' then return; end if;

  -- 1) read the answer to the previous Instagram request
  select id into last_id from public.bot_req order by made_at desc limit 1;
  if last_id is not null then
    for m in select jsonb_array_elements(r.content::jsonb -> 'data')
             from net._http_response r where r.id = last_id and r.status_code = 200 loop
      if m ->> 'media_product_type' = 'REELS'
         and not exists (select 1 from public.bot_seen s where s.id = m ->> 'id') then
        age := now() - (m ->> 'timestamp')::timestamptz;
        if age > interval '30 hours' then
          insert into public.bot_seen (id) values (m ->> 'id') on conflict do nothing;
        elsif age >= interval '10 minutes' then
          insert into public.bot_seen (id) values (m ->> 'id') on conflict do nothing;
          perform public.bot_dispatch(m ->> 'id');   -- new reel -> 10 trial reels
        end if;
      end if;
    end loop;
  end if;

  -- 2) queued reels whose waiting time is over
  select value into pend from public.bot_config where key = 'pending_after';
  if pend is not null and pend <> '' and pend::timestamptz <= now() then
    update public.bot_config set value = '' where key = 'pending_after';
    perform public.bot_dispatch(null);
  end if;

  -- 3) ask Instagram again (answer is read on the next run)
  delete from public.bot_req;
  insert into public.bot_req (id)
  select net.http_get('https://graph.instagram.com/v23.0/' || uid ||
                      '/media?fields=id,media_product_type,timestamp&limit=15&access_token=' || tok);
end $$;

select cron.unschedule('trial-bot-poll') where exists (select 1 from cron.job where jobname = 'trial-bot-poll');
select cron.schedule('trial-bot-poll', '*/5 * * * *', 'select public.bot_poll()');

-- reel slots: wake GitHub at 12:26 and 20:26 Muscat to publish the scheduled reel
select cron.unschedule('reel-slots') where exists (select 1 from cron.job where jobname = 'reel-slots');
select cron.schedule('reel-slots', '26 8,16 * * *', 'select public.bot_dispatch(null)');
