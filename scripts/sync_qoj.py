"""Read account-scoped QOJ metadata; never download submission source code."""
import argparse
import datetime as dt
import json
from pathlib import Path
import re
from urllib.parse import quote, urlsplit, parse_qs
import sync_oj as sync

ORIGIN = 'https://qoj.ac'

def parse_submissions(text, handle):
    table = sync.SubmissionTable()
    table.feed(text)
    records = []
    for cells in table.rows:
        if len(cells) < 9:
            continue
        # A suffix badge such as '#' is not part of the account name.
        owners = [urlsplit(x).path for x in cells[2]['links']]
        if '/user/profile/' + handle not in owners:
            raise ValueError('QOJ submission table contains a different account')
        if not re.fullmatch(r'(?:AC|Accepted)(?:\s*[✓✔])?', cells[3]['text'], re.I):
            continue
        link = next((x for x in cells[1]['links'] if re.fullmatch(r'/(?:contest/\d+/)?problem/\d+', urlsplit(x).path)), None)
        if not link:
            raise ValueError('QOJ accepted row has no recognized problem link')
        pid = urlsplit(link).path.split('/')[-1]
        stamp = dt.datetime.strptime(cells[-1]['text'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=dt.timezone(dt.timedelta(hours=8))).astimezone(dt.timezone.utc).isoformat().replace('+00:00', 'Z')
        records.append({'platform':'qoj', 'id':pid, 'title':re.sub(r'^#\d+\.\s*', '', cells[1]['text']),
            'url':ORIGIN + urlsplit(link).path, 'canonical_problem_url':ORIGIN + '/problem/' + pid,
            'status':'AC', 'rating':None, 'level':'', 'tags':[], 'accepted_at':stamp,
            'first_accepted_at':stamp, 'source':'api', 'notes':''})
    return records, len(table.rows)

def pull(handle, previous):
    if not re.fullmatch(r'[\w.-]{1,100}', handle):
        raise ValueError('Invalid QOJ username')
    records = []
    seen = set()
    for page in range(1, 81):
        url = ORIGIN + '/submissions?submitter=' + quote(handle) + '&page=' + str(page)
        try:
            text = sync.get_text(url, attempts=1, headers=sync.session_headers('qoj'))
        except RuntimeError as exc:
            if 'HTTP 403' in str(exc):
                raise RuntimeError('QOJ HTTP 403: normal browser verification required; retained verified records') from None
            raise
        if re.search(r'Just a moment|cf-chl|Access denied', text, re.I):
            raise RuntimeError('QOJ browser verification required; retained verified records')
        # Verify the filter as well as each row; an unscoped empty page is not zero AC.
        if not re.search(r'<input\b[^>]*name=["\']submitter["\'][^>]*value=["\']' + re.escape(handle) + r'["\']', text):
            raise ValueError('Cannot confirm QOJ account filter')
        batch, row_count = parse_submissions(text, handle)
        fingerprint = tuple((p['id'],p['accepted_at']) for p in batch)
        # Empty-AC pages can still contain WA rows, so only deduplicate nonempty batches.
        if fingerprint and fingerprint in seen:
            raise ValueError('QOJ pagination did not advance')
        seen.add(fingerprint)
        records.extend(batch)
        following = [sync.unescape(x) for x in re.findall(r'href=["\']([^"\']+)["\']', text)]
        more = any(urlsplit(x).path == '/submissions' and parse_qs(urlsplit(x).query).get('submitter') == [handle] and parse_qs(urlsplit(x).query).get('page') == [str(page+1)] for x in following)
        if not more:
            if not row_count and not re.search(r'No submissions|No records|暂无', text, re.I):
                raise ValueError('Cannot confirm QOJ submission table')
            return {'problems':sync.merge_problems([],records), 'contests':[], 'rating':{}, 'partial':False, 'history_complete':True, 'cursor':None}
    raise ValueError('QOJ history exceeds bounded scan; previous records retained')

def import_browser(path, handle):
    pages = sync.read_json(path, [])
    if not isinstance(pages,list) or not pages:
        raise ValueError('Missing browser-captured pages')
    records = []
    for number, page in enumerate(pages,1):
        u = urlsplit(page.get('url',''))
        query = parse_qs(u.query)
        if u.scheme!='https' or u.netloc!='qoj.ac' or u.path!='/submissions' or query.get('submitter')!=[handle] or int(query.get('page',['1'])[0])!=number or page.get('username')!=handle:
            raise ValueError('Wrong account or noncontiguous browser pages')
        batch, _ = parse_submissions(page.get('table',''), handle)
        records.extend(batch)
    return {'schema':1,'platform':'qoj','handle':handle,'verified_at':sync.now_iso(),
        'verification':'authorized browser, account-scoped submission tables',
        'pages':len(pages),'problems':sync.merge_problems([],records)}

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--import-browser',type=Path,required=True)
    parser.add_argument('--handle',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    data=import_browser(args.import_browser,args.handle)
    sync.atomic_json(args.output,data)
    print('Verified QOJ records:',len(data['problems']))
