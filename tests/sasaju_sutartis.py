"""Vienintelė vieta būsimų sąsajų susiejimui. Tikslūs pavadinimai yra SIŪLOMI,
ne patvirtinti. Jeigu realizacija kitokia, pakeisti čia / JSON, ne assert.
"""
import json
from pathlib import Path
from django.urls import reverse, NoReverseMatch
from django.apps import apps

ROUTES = {
    'laikai': ['tvarkarastis:mano_laikai','tvarkarastis:galimi_laikai'],
    'laikas_create': ['tvarkarastis:laikas_sukurti','tvarkarastis:galimo_laiko_kurimas'],
    'laikas_edit': ['tvarkarastis:laikas_redaguoti','tvarkarastis:galimo_laiko_redagavimas'],
    'laikas_delete': ['tvarkarastis:laikas_salinti','tvarkarastis:galimo_laiko_salinimas'],
    'admin_laikai': ['tvarkarastis:admin_laikai','tvarkarastis:treneriu_laikai'],
    'create': ['tvarkarastis:admin_sukurti','tvarkarastis:treniruotes_kurimas','tvarkarastis:treniruote_sukurti'],
    'edit': ['tvarkarastis:admin_redaguoti','tvarkarastis:treniruotes_redagavimas','tvarkarastis:treniruote_redaguoti'],
    'publish': ['tvarkarastis:admin_paskelbti','tvarkarastis:treniruote_paskelbti'],
    'cancel': ['tvarkarastis:admin_atsaukti','tvarkarastis:treniruote_atsaukti'],
    'delete': ['tvarkarastis:admin_salinti','tvarkarastis:treniruote_salinti'],
    'trainer_list': ['tvarkarastis:trenerio_tvarkarastis','tvarkarastis:mano_treniruotes'],
    'proposal': ['tvarkarastis:admin_siulyti','tvarkarastis:siulyti_laika'],
    'proposal_answer': ['tvarkarastis:atsakyti_i_pasiulyma','tvarkarastis:trenerio_atsakymas'],
    'attendance': ['tvarkarastis:lankomumas','tvarkarastis:lankomumo_registravimas','lankomumas:registruoti'],
    'report': ['tvarkarastis:ataskaitos','ataskaitos:index','ataskaitos:ataskaitos'],
    'request_create': ['paskyros:prasymo_kurimas','bendra:prasymo_kurimas','prasymai:sukurti'],
    'request_edit': ['paskyros:prasymo_redagavimas','bendra:prasymo_redagavimas','prasymai:redaguoti'],
    'request_list': ['paskyros:prasymai','bendra:prasymai','prasymai:index'],
    'membership_admin': ['narystes:admin_narystes','narystes:narysciu_sarasas'],
}
DEFAULT = {
    'routes': {}, 'fields': {}, 'values': {}, 'publish_requires_proposal': True,
    'proposal_model': 'tvarkarastis.LaikoPasiulymas',
    'proposal_fields': {'training':'treniruote','start':'pradzia','state':'busena'},
    'proposal_states': {'accepted':'patvirtinta','rejected':'atmesta'},
    'attendance_model': 'tvarkarastis.Lankomumas',
    'attendance_fields': {'reservation':'rezervacija','state':'busena'},
    'attendance_states': {'present':'dalyvavo','absent':'nedalyvavo','unmarked':'nepazymeta'},
    'request_model': 'bendra.DuomenuSubjektoPrasymas',
    'request_fields': {'client':'naudotojas','type':'tipas','state':'busena','result':'rezultatas','completed':'uzbaigta_at'},
    'request_types': ['prieiga','taisymas','istrynimas','apribojimas','perkeliamumas'],
    'request_completed_state':'uzbaigtas',
    'report_context': {'rows':'ataskaitos','training':'treniruote_id','fill':'uzpildymas','present':'dalyvavo','unmarked':'nepazymeta'},
    'list_context': {'laikai':'laikai','admin_laikai':'laikai','trainer_list':'treniruotes','request_list':'prasymai'},
}
path = Path(__file__).with_name('sasaju_nustatymai.json')
CONFIG = dict(DEFAULT)
if path.exists():
    custom = json.loads(path.read_text(encoding='utf-8-sig'))
    for key, value in custom.items():
        if isinstance(value, dict) and isinstance(CONFIG.get(key), dict):
            CONFIG[key] = {**CONFIG[key], **value}
        else:
            CONFIG[key] = value

class Sasajos:
    def url(self, operation, *args):
        names = CONFIG['routes'].get(operation, ROUTES[operation])
        if isinstance(names, str): names = [names]
        for name in names:
            try:
                return reverse(name, args=args or None)
            except NoReverseMatch:
                continue
        self.skipTest(f'BLOCKED: {operation}: nerasta URL sąsaja {names}; funkcija dar nesukurta arba reikia susieti sasaju_nustatymai.json')

    def model(self, key):
        try:
            return apps.get_model(CONFIG[key])
        except (LookupError, ValueError):
            self.skipTest(f'BLOCKED: {key}: nerastas modelis {CONFIG[key]}; patikrinkite realizaciją / sąsajų sutartį')

    def post(self, operation, *args, data=None, client=None):
        fields = CONFIG['fields'].get(operation, {})
        values = CONFIG['values'].get(operation, {})
        payload = {fields.get(k,k): values.get(k,{}).get(str(v),v) for k,v in (data or {}).items()}
        return (client or self.client).post(self.url(operation,*args),payload)

    def context(self, response, name):
        self.assertEqual(response.status_code,200)
        try:
            return response.context[name]
        except (KeyError, TypeError):
            self.skipTest(f'BLOCKED: nesusietas sąsajos konteksto laukas {name}')

    def listed_ids(self, response, operation):
        objects = self.context(response, CONFIG['list_context'][operation])
        return {x.pk for x in objects}

    def no_server_error(self, response):
        self.assertLess(response.status_code,500,'Sąsaja grąžino serverio klaidą')

    def require_success(self, response):
        self.assertIn(response.status_code,(200,201,302,303),'Veiksmas turi būti leidžiamas')

    def assert_denied(self, response):
        self.assertIn(response.status_code,(302,303,401,403,404),'Neleistina tiesioginė prieiga')
