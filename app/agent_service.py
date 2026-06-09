import asyncio
import functools
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

class AgentService:
    def __init__(self, max_workers: int = 16) -> None:
        # ThreadPoolExecutor to klasa ze standardowej biblioteki Pythona (concurrent.futures). Zarządza stałą
        # pulą wątków, które żyją przez cały czas życia aplikacji. Kiedy masz synchroniczną funkcję (np.
        # graph.invoke(), time.sleep()), zamiast odpalać ją na MainThread (event loop), wrzucasz ją do tej puli
        # przez loop.run_in_executor(self._executor, ...).

        # max_workers=max_workers (domyślnie 16)
        # Ile wątków może równolegle wykonywać ciężką pracę w tym procesie.
        # Kolejne requesty czekają w kolejce, aż któryś wątek się zwolni
        # To nie jest liczba uvicorn workerów — to osobna pula wewnątrz jednego procesu

        # thread_name_prefix="agent-worker"
        # Nadaje wątkom czytelne nazwy w logach i debuggerze:
        # agent-worker_0
        # agent-worker_1
        # itd.

        self._executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="agent-worker",
        )

    def _invoke_graph(self, query: str) -> dict:
        """Synchroniczne, blokujace. Wyobraz sobie tu graph.invoke({...})."""
        thread = threading.current_thread().name
        logger.info(">>> START heavy work in %s (query=%r)", thread, query)
        time.sleep(5)
        logger.info("<<< DONE  heavy work in %s", thread)
        return {"answer": f"echo: {query}", "worker_thread": thread}

    async def ainvoke_graph(self, query: str) -> dict:
        """Async wrapper - praca leci na puli watkow, event loop wolny."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, self._invoke_graph, query)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=True)

    # Czy serwer odpowiada na /ping, kiedy jeden request robi ciezka robote?
    # Tak - ThreadPoolExecutor

    # Czy osiem rownoleglych ciezkich requestow zrobi robote osiem razy szybciej?
    # Nie - GIL (Global Interpreter Lock)

    # GIL — Global Interpreter Lock. To jedna blokada w calym procesie Pythona. W danym momencie tylko jeden watek
    # wykonuje instrukcje Pythona. Masz dwadziescia cztery rdzenie? Masz osiem watkow w puli? Niewazne. Bytecode
    # Pythona leci jeden po drugim. To cecha architektury interpretera takiego jak CPython.

    # Jak to wyglada od srodka? Request wpada, event loop wrzuca prace do puli i wraca — to juz naprawilismy. Worker
    # lapie zadanie i probuje liczyc. Ale zanim wykona jedna instrukcje Pythona, musi zlapac GIL. Jeden watek liczy,
    # reszta czeka w kolejce. Po kilkunastu instrukcjach CPython oddaje GIL — zeby inny watek dostal szanse. I tak
    # w kółko: lap, licz, oddaj, lap, licz, oddaj. Osiem watkow, jeden klucz. System operacyjny widzi osiem watkow,
    # ale bytecode Pythona idzie jak na jednym pasie ruchu.

    # Czemu w ogóle ten GIL jest? Bo CPython liczy referencje do obiektow. Dwa watki naraz inkrementuja i dekrementuja
    # ten sam licznik — masz race condition, corrupted memory, crash. GIL mowi: tylko jeden watek naraz dotyka obiektow
    # Pythona. Proste, dziala, ale kosztem rownoleglosci CPU w czystym Pythonie. To swiadomy kompromis projektowy.

    # GIL nie blokuje wszystkiego na zawsze. Kiedy watek czeka — sleep, socket, dysk — puszcza GIL. Inny watek moze
    # wejsc. Dlatego agent, ktory tylko strzela do np. OpenAI, czesto nie odczuwa GIL-a. Problem zaczyna sie, kiedy
    # watek liczy w Pythonie i nie oddaje GIL-a przez setki milisekund. Wlasnie to symulujemy w /heavy-cpu.

    # Trzy rzeczy, ktore często sprawiają problem lub są źle rozumiane:
    # -> mamy async, wiec jestesmy safe, ale ... async nie dotyka GIL-a przy CPU-bound.
    # -> mamy ThreadPoolExecutor, wiec skalujemy, ale ...  skalujemy responsywnosc, nie rdzenie.
    # -> dodamy workerow uvicorna, ale ... kazdy worker to osobny proces z osobnym GIL-em. To inna strategia,
    #    drozsza w RAM i istnieje lepsze podejście.

    # Podsumowujac dwa swiaty:
    # -> I/O-bound — czekasz na siec, baze, API. Watek puszcza GIL i spi. Inne watki pracuja. Agent uderzający do
    #    GPT — tutaj wszystko jest ok.
    # -> CPU-bound — liczysz w Pythonie: validatory, regex, petle w nodach. GIL trzymany caly czas. Watki nie licza
    #    rownolegle — stoja w kolejce.

    def _cpu_burn(self, iterations: int) -> dict:
        """Pure-Python CPU-bound petla. GIL-locked."""
        thread = threading.current_thread().name
        t0 = time.perf_counter()
        total = 0
        for i in range(iterations):
            total += i * i
        elapsed = (time.perf_counter() - t0) * 1000
        return {
            "iterations": iterations,
            "worker_thread": thread,
            "cpu_time_ms": elapsed,
            "checksum": total,
        }

    async def acpu_burn(self, iterations: int) -> dict:
        loop = asyncio.get_running_loop()
        call = functools.partial(self._cpu_burn, iterations)
        return await loop.run_in_executor(self._executor, call)