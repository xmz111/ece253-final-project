"""Regression checks for raw Tesseract TSV words (not CSV quoting)."""
import unittest
from run_final import parse_tsv, norm

HEADER = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'

def line(word, confidence=90, level=5):
    return f'{level}\t1\t1\t1\t1\t1\t0\t0\t10\t10\t{confidence}\t{word}\n'

class RawTsvTest(unittest.TestCase):
    def test_leading_quote_does_not_consume_rows(self):
        text=HEADER+line('"noise',12)+line('SAMPLE',97)+line('0169',96)
        words=parse_tsv(text)
        self.assertEqual([x['text'] for x in words],['"noise','SAMPLE','0169'])
        self.assertEqual([x['confidence'] for x in words],[12,97,96])
        self.assertEqual(norm(' '.join(x['text'] for x in words)),'NOISESAMPLE0169')

    def test_quotes_on_different_rows_are_literal(self):
        text=HEADER+line('"ABC')+line('123')+line('DEF"')
        self.assertEqual([x['text'] for x in parse_tsv(text)],['"ABC','123','DEF"'])

    def test_nonword_and_blank_rows_are_excluded(self):
        text=HEADER+line('',-1,4)+line('   ',0)+line('X',-1)+line('42',99)
        self.assertEqual(parse_tsv(text),[{'text':'X','confidence':0.0},{'text':'42','confidence':99.0}])

if __name__=='__main__':unittest.main()
