from pathlib import Path
import sys
import unittest
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'tools/algo' if (BASE/'tools/algo').is_dir() else BASE/'scripts'))
import sync_qoj as q

def row(owner='lostin', verdict='AC ✓', path='/contest/12/problem/73'):
    return f'<table><tr><td>1</td><td><a href="{path}">#73. Example</a></td><td><a href="/user/profile/{owner}">{owner}</a> #</td><td>{verdict}</td><td>1ms</td><td>1kb</td><td>C++</td><td>1kb</td><td>2026-12-20 13:33:33</td></tr></table>'

class QOJTests(unittest.TestCase):
    def test_contest_paths_checkmark_badges_and_real_dates(self):
        records,count=q.parse_submissions(row(),'lostin')
        self.assertEqual(count,1)
        self.assertEqual(records[0]['id'],'73')
        self.assertEqual(records[0]['title'],'Example')
        self.assertEqual(records[0]['accepted_at'],'2026-12-20T05:33:33Z')
        self.assertEqual(q.parse_submissions(row(verdict='WA'),'lostin')[0],[])
        with self.assertRaises(ValueError):q.parse_submissions(row(owner='other'),'lostin')

    def test_challenge_is_not_empty_success(self):
        with patch.object(q.sync,'get_text',return_value='<title>Just a moment</title>'):
            with self.assertRaisesRegex(RuntimeError,'verification'):q.pull('lostin',{})

    def test_old_live_api_keeps_explicitly_verified_qoj_fallback(self):
        config={'owner':'lost.in','platforms':[{'id':'qoj','handle':'lostin','mode':'auto','live_fallback':True}]}
        old={'platforms':[{'id':'qoj','handle':'lostin','sync_status':'blocked'}],
             'problems':[{'platform':'qoj','id':'73','status':'AC','source':'api'}], 'contests':[]}
        snapshot={'schema':2,'owner':'lost.in','platforms':[],'problems':[],'contests':[]}
        with patch.object(q.sync,'get_json',return_value=snapshot):
            result=q.sync.public_snapshot(config,[],[],old)
        self.assertEqual(result['platforms'][0]['sync_status'],'blocked')
        self.assertEqual(result['problems'][0]['id'],'73')
        config['platforms'][0]['live_fallback']=False
        with patch.object(q.sync,'get_json',return_value=snapshot):
            with self.assertRaises(ValueError):q.sync.public_snapshot(config,[],[],old)

    def test_pagination_reads_wa_only_pages_and_finishes_on_scoped_table(self):
        first='<input name="submitter" value="lostin">'+row(verdict='WA')+'<a href="/submissions?submitter=lostin&amp;page=2">2</a>'
        second='<input name="submitter" value="lostin">'+row()
        with patch.object(q.sync,'get_text',side_effect=[first,second]):
            result=q.pull('lostin',{})
        self.assertTrue(result['history_complete'])
        self.assertEqual(len(result['problems']),1)
