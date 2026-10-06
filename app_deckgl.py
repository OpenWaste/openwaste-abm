"""Experimental map-first interface: solara run app_deckgl.py --port 8780."""
from pathlib import Path
import solara
import reacton.ipywidgets as widgets
import app as shared
from deck_map import DeckAgentMap
from map_data import population_counts

ABOUT_TEXT = Path(__file__).with_name("ABOUT.md").read_text(encoding="utf-8")


@solara.component
def KeyMetrics(model):
    shared.refresh_counter.get()
    records = model.disposal_records
    correct = sum(r.correctly_sorted for r in records)
    accuracy = f'{correct / len(records):.0%}' if records else '—'
    avoided = model.research_metrics()['avoided_co2e_kg']
    with solara.Row(classes=['ow-metrics']):
        for label, value in [('CORRECT SORTING', accuracy),
                             ('DISPOSED ITEMS', str(len(records))),
                             ('CO₂e AVOIDED (kg)', f'{avoided:.2f}')]:
            solara.HTML(tag='div', unsafe_innerHTML=f'<small>{label}</small><strong>{value}</strong>')
    solara.Text('Illustrative CO₂e avoided vs landfill · disposed waste only', classes=['ow-impact-note'])


@solara.component
def PlaybackControls(model):
    shared.refresh_counter.get()
    counts = population_counts(model)
    minute = model.minute_of_day
    with solara.Column(classes=['ow-playback'], gap='4px'):
        with solara.Row(classes=['ow-playback-status'], gap='8px'):
            widgets.Button(description='Pause' if shared.playing.value else 'Play',
                           on_click=shared.toggle_play,button_style='primary',layout={'width':'72px'})
            widgets.Button(description='Step',on_click=shared.step_model,
                           disabled=shared.playing.value,layout={'width':'60px'})
            for label, value in [('MODEL TIME', f'{minute//60%24:02d}:{minute%60:02d}'),
                                 ('ON CAMPUS', str(counts['active'])),
                                 ('TRAVELLING', str(counts['travelling'])),
                                 ('AT DESTINATIONS', str(counts['at_destinations']))]:
                solara.HTML(tag='div', classes=['ow-playback-count'],
                            unsafe_innerHTML=f'<small>{label}</small><strong>{value}</strong>')
        with solara.Row(classes=['ow-playback-speed'], gap='12px'):
            solara.SliderInt(f'Steps/update: {shared.steps_per_update.value}',
                             value=shared.steps_per_update,min=1,max=10)
            solara.SliderFloat(f'Update interval: {shared.step_delay.value:.1f} s',
                               value=shared.step_delay,min=.1,max=2,step=.1)


@solara.component
def Parameters():
    solara.SliderInt('Population size', value=shared.pop_size, min=10, max=5000, step=10)
    solara.InputInt('Random seed', value=shared.random_seed)
    solara.SliderFloat('Walking speed (m/s)',value=shared.walking_speed,min=.5,max=2,step=.1)
    shared.CompactCheckbox(label='Smart bin feedback',value=shared.smart_bins)
    shared.CompactCheckbox(label='Education screens',value=shared.screens)
    solara.Select(label='Ambassadors',value=shared.ambassador_mode,values=['off','targeted','random'])
    shared.CompactCheckbox(label='Compost available',value=shared.compost_enabled)
    solara.SliderInt('Cleaning agents',value=shared.cleaner_count,min=0,max=5)
    solara.SliderInt('Minutes between emptying bins',value=shared.cleaning_interval,min=0,max=120)
    solara.InputFloat('Waste (kg/person/hour)',value=shared.waste_rate,
                     on_value=lambda v: shared.waste_rate.set(max(0.,v or 0.)))
    solara.SliderInt('Station reach (m)',value=shared.disposal_radius,min=1,max=30)
    solara.Text('Apply with Reset. Intervention defaults apply to every station.')
    widgets.Button(description='Reset model',on_click=shared.reset_model,disabled=shared.playing.value)


@solara.component
def Page():
    shared.PlayLoop()
    model = shared.model_state.value
    panel, set_panel = solara.use_state(None)
    selected, set_selected = solara.use_state('')
    def select_station(station_id):
        set_selected(station_id)
        if station_id:
            set_panel('Station')
    solara.Style(Path(__file__).with_name('map_interface.css').read_text())
    with solara.Column(classes=['ow-map-app'],gap='0'):
        DeckAgentMap(model, height='100dvh', on_station=select_station)
        with solara.Row(classes=['ow-toolbar'],gap='8px'):
            solara.HTML(tag='div',unsafe_innerHTML='<strong>Agent-based model for granular waste behavior at the community scale</strong>',classes=['ow-brand'])
            with solara.Row(classes=['ow-panel-buttons'], gap='8px'):
                for title in ['Parameters','Results','Details','About']:
                    widgets.Button(description=title,on_click=lambda title=title:set_panel(None if panel==title else title),
                                   layout={'width':'94px'},button_style='info' if panel==title else '').key(title)
        with solara.Row(classes=['ow-console'], gap='12px'):
            PlaybackControls(model)
            with solara.Column(classes=['ow-impact'], gap='4px'):
                KeyMetrics(model)
        if panel:
            with solara.Column(classes=['ow-drawer', 'ow-left' if panel=='Parameters' else 'ow-right'],gap='8px'):
                with solara.Row(justify='space-between'):
                    solara.Text(panel,style={'font-size':'20px','font-weight':'600'})
                    widgets.Button(description='Close',on_click=lambda:set_panel(None),layout={'width':'64px'})
                if panel=='Parameters':
                    with solara.Column(classes=['ow-parameters'], gap='2px'):
                        Parameters()
                elif panel=='Results':
                    shared.ResearchOutcomes(model)
                    shared.SortingChart(model)
                    shared.DestinationChart(model)
                    shared.DiversionMassChart(model)
                elif panel=='Details':
                    solara.Text('An optional snapshot. Updates only when refreshed.')
                    shared.WasteDetails(model).key(f'details-{shared.model_epoch.value}')
                elif panel=='About':
                    solara.Markdown(ABOUT_TEXT)
                elif panel=='Station':
                    station = model.station_map.get(selected)
                    if station:
                        solara.Text(f'{station.station_id} · {station.label}' if station.label else station.station_id)
                        solara.Text('Changes apply immediately. Ambassador activity follows the configured hours.')
                        for attribute,label in [('compost_enabled','Compost'),('smart','Smart feedback'),('screen','Screen'),('ambassador','Ambassador')]:
                            shared.CompactCheckbox(label=label,value=getattr(station,attribute),
                                on_value=lambda v,st=station,attr=attribute:shared.set_station_option(st,attr,v)).key(f'{station.station_id}-{attribute}-{shared.model_epoch.value}')
        solara.HTML(tag='div',classes=['ow-legend'],unsafe_innerHTML=(
            '<b>Agents</b> &nbsp; <span style="color:#15803d">●</span> Engaged &nbsp; '
            '<span style="color:#d97706">●</span> Eager &nbsp; '
            '<span style="color:#dc2626">●</span> Uninvolved &nbsp; '
            '<span style="color:#2563eb">●</span> Passive'
            '<br><b>Stations: correct sorting</b> &nbsp; '
            '<span style="color:#15803d">●</span> ≥75% &nbsp; '
            '<span style="color:#d97706">●</span> 50–&lt;75% &nbsp; '
            '<span style="color:#dc2626">●</span> &lt;50% &nbsp; '
            '<span style="color:#6b7280">●</span> No disposals'
            '<small>Dots = travelling · Hover locations for descriptions and destination counts<br>Click a station to edit interventions · Provisional research assumptions</small>'))
