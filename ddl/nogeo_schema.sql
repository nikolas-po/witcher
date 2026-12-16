--
-- PostgreSQL database dump
--

-- Dumped from database version 14.5
-- Dumped by pg_dump version 14.5

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: category; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.category (
    id smallint NOT NULL,
    record_type_id smallint NOT NULL,
    name character varying(100) NOT NULL
);


ALTER TABLE public.category OWNER TO postgres;

--
-- Name: TABLE category; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.category IS 'Категория (характеристика типа записи)';


--
-- Name: COLUMN category.id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.category.id IS 'Уникальный ключ для категории';


--
-- Name: COLUMN category.record_type_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.category.record_type_id IS 'Тип, к которому относится категория (record_type.id)';


--
-- Name: COLUMN category.name; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.category.name IS 'Название категории: «ведьмак», «вампир», «король» и т. п.';


--
-- Name: equipment; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.equipment (
    id smallint NOT NULL,
    name character varying(100) NOT NULL
);


ALTER TABLE public.equipment OWNER TO postgres;

--
-- Name: TABLE equipment; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.equipment IS 'Умение / снаряжение';


--
-- Name: COLUMN equipment.id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.equipment.id IS 'Уникальный ключ для умения / снаряжения';


--
-- Name: COLUMN equipment.name; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.equipment.name IS 'Название: «Магия», «Серебряный меч» и т. д. (после нормализации регистра)';


--
-- Name: faction; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.faction (
    id smallint NOT NULL,
    name character varying(100) NOT NULL,
    parent_id smallint
);


ALTER TABLE public.faction OWNER TO postgres;

--
-- Name: TABLE faction; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.faction IS 'Фракция';


--
-- Name: COLUMN faction.id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.faction.id IS 'Уникальный ключ для фракции';


--
-- Name: COLUMN faction.name; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.faction.name IS 'Название фракции: «Школа Волка», «Нежить» и т. д.';


--
-- Name: COLUMN faction.parent_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.faction.parent_id IS 'Родительская фракция (faction.id); NULL — верхний уровень';


--
-- Name: image; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.image (
    id smallint NOT NULL,
    filename character varying(255) NOT NULL,
    source_url text NOT NULL
);


ALTER TABLE public.image OWNER TO postgres;

--
-- Name: TABLE image; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.image IS 'Изображение';


--
-- Name: COLUMN image.id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.image.id IS 'Уникальный ключ для изображения';


--
-- Name: COLUMN image.filename; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.image.filename IS 'Имя файла: Geralt_of_Rivia.png';


--
-- Name: COLUMN image.source_url; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.image.source_url IS 'Ссылка на источник изображения';


--
-- Name: municipality; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.municipality (
    id smallint NOT NULL,
    name character varying(100) NOT NULL,
    osm_id integer NOT NULL,
    lon_min double precision NOT NULL,
    lon_max double precision NOT NULL,
    lat_min double precision NOT NULL,
    lat_max double precision NOT NULL
);


ALTER TABLE public.municipality OWNER TO postgres;

--
-- Name: municipality_edge; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.municipality_edge (
    municipality_id smallint NOT NULL,
    ring smallint NOT NULL,
    seq smallint NOT NULL,
    x1 double precision NOT NULL,
    y1 double precision NOT NULL,
    x2 double precision NOT NULL,
    y2 double precision NOT NULL,
    ymin double precision GENERATED ALWAYS AS (LEAST(y1, y2)) STORED,
    ymax double precision GENERATED ALWAYS AS (GREATEST(y1, y2)) STORED,
    CONSTRAINT chk_municipality_edge_ring CHECK ((ring = ANY (ARRAY[0, 1])))
);


ALTER TABLE public.municipality_edge OWNER TO postgres;

--
-- Name: place; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.place (
    id smallint NOT NULL,
    name character varying(100) NOT NULL,
    lon double precision NOT NULL,
    lat double precision NOT NULL,
    CONSTRAINT chk_place_lat_range CHECK (((lat >= (59.5767)::double precision) AND (lat <= (67.5212)::double precision))),
    CONSTRAINT chk_place_lon_range CHECK (((lon >= (47.9267)::double precision) AND (lon <= (64.0467)::double precision)))
);


ALTER TABLE public.place OWNER TO postgres;

--
-- Name: TABLE place; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.place IS 'Населённый пункт';


--
-- Name: COLUMN place.id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.place.id IS 'Уникальный ключ для населённого пункта';


--
-- Name: COLUMN place.name; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.place.name IS 'Название НП: Сыктывкар, Воркута и т. д. (26 значений)';


--
-- Name: COLUMN place.lon; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.place.lon IS 'Долгота центра НП';


--
-- Name: COLUMN place.lat; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.place.lat IS 'Широта центра НП';


--
-- Name: race; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.race (
    id smallint NOT NULL,
    name character varying(100) NOT NULL
);


ALTER TABLE public.race OWNER TO postgres;

--
-- Name: TABLE race; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.race IS 'Раса / вид';


--
-- Name: COLUMN race.id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.race.id IS 'Уникальный ключ для расы / вида';


--
-- Name: COLUMN race.name; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.race.name IS 'Название расы / вида: человек, эльф, гном, вампир и т. д.';


--
-- Name: rank; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.rank (
    id smallint NOT NULL,
    name character varying(100) NOT NULL
);


ALTER TABLE public.rank OWNER TO postgres;

--
-- Name: TABLE rank; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.rank IS 'Титул';


--
-- Name: COLUMN rank.id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.rank.id IS 'Уникальный ключ для титула';


--
-- Name: COLUMN rank.name; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.rank.name IS 'Название титула: король, королева, император, принцесса';


--
-- Name: record; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.record (
    id character varying(12) NOT NULL,
    record_type_id smallint NOT NULL,
    category_id smallint NOT NULL,
    place_id smallint NOT NULL,
    faction_id smallint NOT NULL,
    race_id smallint,
    rank_id smallint,
    image_id smallint NOT NULL,
    work_id smallint NOT NULL,
    name character varying(255) NOT NULL,
    name_orig character varying(255),
    description text,
    danger_level smallint NOT NULL,
    lat double precision NOT NULL,
    lon double precision NOT NULL,
    CONSTRAINT chk_record_danger_level_range CHECK (((danger_level >= 1) AND (danger_level <= 5))),
    CONSTRAINT chk_record_lat_range CHECK (((lat >= (59.5767)::double precision) AND (lat <= (67.5212)::double precision))),
    CONSTRAINT chk_record_lon_range CHECK (((lon >= (47.9267)::double precision) AND (lon <= (64.0467)::double precision)))
);


ALTER TABLE public.record OWNER TO postgres;

--
-- Name: TABLE record; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.record IS 'Запись предметной области';


--
-- Name: COLUMN record.id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.id IS 'Уникальный ключ для записи (WITCH-001…); исходные сохраняются, новые продолжают нумерацию';


--
-- Name: COLUMN record.record_type_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.record_type_id IS 'Тип записи (record_type.id)';


--
-- Name: COLUMN record.category_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.category_id IS 'Категория (category.id), согласована с типом';


--
-- Name: COLUMN record.place_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.place_id IS 'Населённый пункт (place.id)';


--
-- Name: COLUMN record.faction_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.faction_id IS 'Фракция (faction.id)';


--
-- Name: COLUMN record.race_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.race_id IS 'Раса / вид (race.id); NULL у локаций, артефактов, сущностей';


--
-- Name: COLUMN record.rank_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.rank_id IS 'Титул (rank.id); NULL, если титула нет';


--
-- Name: COLUMN record.image_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.image_id IS 'Изображение (image.id)';


--
-- Name: COLUMN record.work_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.work_id IS 'Произведение первого появления (work.id)';


--
-- Name: COLUMN record.name; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.name IS 'Название на русском: «Геральт из Ривии»';


--
-- Name: COLUMN record.name_orig; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.name_orig IS 'Оригинальное название: «Geralt of Rivia»; может отсутствовать';


--
-- Name: COLUMN record.description; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.description IS 'Краткое описание записи';


--
-- Name: COLUMN record.danger_level; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.danger_level IS 'Уровень опасности, целое 1…5';


--
-- Name: COLUMN record.lat; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.lat IS 'Широта записи (центр НП + смещение)';


--
-- Name: COLUMN record.lon; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record.lon IS 'Долгота записи';


--
-- Name: record_equipment; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.record_equipment (
    record_id character varying(12) NOT NULL,
    equipment_id smallint NOT NULL
);


ALTER TABLE public.record_equipment OWNER TO postgres;

--
-- Name: TABLE record_equipment; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.record_equipment IS 'Связь записи с умениями / снаряжением (многие-ко-многим)';


--
-- Name: COLUMN record_equipment.record_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record_equipment.record_id IS 'Часть составного уникального ключа для связи: запись (record.id)';


--
-- Name: COLUMN record_equipment.equipment_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record_equipment.equipment_id IS 'Часть составного уникального ключа для связи: умение / снаряжение (equipment.id)';


--
-- Name: record_type; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.record_type (
    id smallint NOT NULL,
    name character varying(100) NOT NULL
);


ALTER TABLE public.record_type OWNER TO postgres;

--
-- Name: TABLE record_type; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.record_type IS 'Тип записи';


--
-- Name: COLUMN record_type.id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record_type.id IS 'Уникальный ключ для типа записи';


--
-- Name: COLUMN record_type.name; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.record_type.name IS 'Название типа: персонаж, монстр, локация, артефакт, сущность';


--
-- Name: work; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.work (
    id smallint NOT NULL,
    title character varying(150) NOT NULL
);


ALTER TABLE public.work OWNER TO postgres;

--
-- Name: TABLE work; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.work IS 'Произведение первого появления';


--
-- Name: COLUMN work.id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.work.id IS 'Уникальный ключ для произведения';


--
-- Name: COLUMN work.title; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.work.title IS 'Название произведения: «Кровь эльфов», «Ведьмак 3 (игра)» и т. д.';


--
-- Name: category category_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.category
    ADD CONSTRAINT category_pkey PRIMARY KEY (id);


--
-- Name: equipment equipment_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.equipment
    ADD CONSTRAINT equipment_pkey PRIMARY KEY (id);


--
-- Name: faction faction_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.faction
    ADD CONSTRAINT faction_pkey PRIMARY KEY (id);


--
-- Name: image image_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.image
    ADD CONSTRAINT image_pkey PRIMARY KEY (id);


--
-- Name: municipality municipality_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.municipality
    ADD CONSTRAINT municipality_pkey PRIMARY KEY (id);


--
-- Name: municipality_edge pk_municipality_edge; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.municipality_edge
    ADD CONSTRAINT pk_municipality_edge PRIMARY KEY (municipality_id, ring, seq);


--
-- Name: record_equipment pk_record_id_equipment_id; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record_equipment
    ADD CONSTRAINT pk_record_id_equipment_id PRIMARY KEY (record_id, equipment_id);


--
-- Name: place place_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.place
    ADD CONSTRAINT place_pkey PRIMARY KEY (id);


--
-- Name: race race_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.race
    ADD CONSTRAINT race_pkey PRIMARY KEY (id);


--
-- Name: rank rank_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.rank
    ADD CONSTRAINT rank_pkey PRIMARY KEY (id);


--
-- Name: record record_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record
    ADD CONSTRAINT record_pkey PRIMARY KEY (id);


--
-- Name: record_type record_type_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record_type
    ADD CONSTRAINT record_type_pkey PRIMARY KEY (id);


--
-- Name: category uniq_category_record_type_id_id; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.category
    ADD CONSTRAINT uniq_category_record_type_id_id UNIQUE (record_type_id, id);


--
-- Name: category uniq_category_record_type_id_name; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.category
    ADD CONSTRAINT uniq_category_record_type_id_name UNIQUE (record_type_id, name);


--
-- Name: equipment uniq_equipment_name; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.equipment
    ADD CONSTRAINT uniq_equipment_name UNIQUE (name);


--
-- Name: faction uniq_faction_name; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.faction
    ADD CONSTRAINT uniq_faction_name UNIQUE (name);


--
-- Name: image uniq_image_filename; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.image
    ADD CONSTRAINT uniq_image_filename UNIQUE (filename);


--
-- Name: municipality uniq_municipality_name; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.municipality
    ADD CONSTRAINT uniq_municipality_name UNIQUE (name);


--
-- Name: municipality uniq_municipality_osm_id; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.municipality
    ADD CONSTRAINT uniq_municipality_osm_id UNIQUE (osm_id);


--
-- Name: place uniq_place_name; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.place
    ADD CONSTRAINT uniq_place_name UNIQUE (name);


--
-- Name: race uniq_race_name; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.race
    ADD CONSTRAINT uniq_race_name UNIQUE (name);


--
-- Name: rank uniq_rank_name; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.rank
    ADD CONSTRAINT uniq_rank_name UNIQUE (name);


--
-- Name: record_type uniq_record_type_name; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record_type
    ADD CONSTRAINT uniq_record_type_name UNIQUE (name);


--
-- Name: work uniq_work_title; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.work
    ADD CONSTRAINT uniq_work_title UNIQUE (title);


--
-- Name: work work_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.work
    ADD CONSTRAINT work_pkey PRIMARY KEY (id);


--
-- Name: idx_category_record_type_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_category_record_type_id ON public.category USING btree (record_type_id);


--
-- Name: idx_faction_parent_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_faction_parent_id ON public.faction USING btree (parent_id);


--
-- Name: idx_municipality_edge_y; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_municipality_edge_y ON public.municipality_edge USING btree (municipality_id, ymin, ymax);


--
-- Name: idx_place_lat; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_place_lat ON public.place USING btree (lat);


--
-- Name: idx_place_lat_lon; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_place_lat_lon ON public.place USING btree (lat, lon);


--
-- Name: idx_place_lon; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_place_lon ON public.place USING btree (lon);


--
-- Name: idx_record_category_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_category_id ON public.record USING btree (category_id);


--
-- Name: idx_record_danger_level; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_danger_level ON public.record USING btree (danger_level);


--
-- Name: idx_record_equipment_equipment_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_equipment_equipment_id ON public.record_equipment USING btree (equipment_id);


--
-- Name: idx_record_faction_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_faction_id ON public.record USING btree (faction_id);


--
-- Name: idx_record_image_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_image_id ON public.record USING btree (image_id);


--
-- Name: idx_record_lat; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_lat ON public.record USING btree (lat);


--
-- Name: idx_record_lat_lon; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_lat_lon ON public.record USING btree (lat, lon);


--
-- Name: idx_record_lon; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_lon ON public.record USING btree (lon);


--
-- Name: idx_record_place_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_place_id ON public.record USING btree (place_id);


--
-- Name: idx_record_race_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_race_id ON public.record USING btree (race_id);


--
-- Name: idx_record_rank_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_rank_id ON public.record USING btree (rank_id);


--
-- Name: idx_record_record_type_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_record_type_id ON public.record USING btree (record_type_id);


--
-- Name: idx_record_work_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_record_work_id ON public.record USING btree (work_id);


--
-- Name: category fk_category_record_type; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.category
    ADD CONSTRAINT fk_category_record_type FOREIGN KEY (record_type_id) REFERENCES public.record_type(id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: faction fk_faction_parent; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.faction
    ADD CONSTRAINT fk_faction_parent FOREIGN KEY (parent_id) REFERENCES public.faction(id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: municipality_edge fk_municipality_edge_municipality; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.municipality_edge
    ADD CONSTRAINT fk_municipality_edge_municipality FOREIGN KEY (municipality_id) REFERENCES public.municipality(id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: record fk_record_category; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record
    ADD CONSTRAINT fk_record_category FOREIGN KEY (category_id) REFERENCES public.category(id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: record fk_record_category_type; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record
    ADD CONSTRAINT fk_record_category_type FOREIGN KEY (record_type_id, category_id) REFERENCES public.category(record_type_id, id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: record_equipment fk_record_equipment_equipment; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record_equipment
    ADD CONSTRAINT fk_record_equipment_equipment FOREIGN KEY (equipment_id) REFERENCES public.equipment(id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: record_equipment fk_record_equipment_record; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record_equipment
    ADD CONSTRAINT fk_record_equipment_record FOREIGN KEY (record_id) REFERENCES public.record(id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: record fk_record_faction; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record
    ADD CONSTRAINT fk_record_faction FOREIGN KEY (faction_id) REFERENCES public.faction(id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: record fk_record_image; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record
    ADD CONSTRAINT fk_record_image FOREIGN KEY (image_id) REFERENCES public.image(id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: record fk_record_place; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record
    ADD CONSTRAINT fk_record_place FOREIGN KEY (place_id) REFERENCES public.place(id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: record fk_record_race; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record
    ADD CONSTRAINT fk_record_race FOREIGN KEY (race_id) REFERENCES public.race(id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: record fk_record_rank; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record
    ADD CONSTRAINT fk_record_rank FOREIGN KEY (rank_id) REFERENCES public.rank(id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: record fk_record_record_type; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record
    ADD CONSTRAINT fk_record_record_type FOREIGN KEY (record_type_id) REFERENCES public.record_type(id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- Name: record fk_record_work; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.record
    ADD CONSTRAINT fk_record_work FOREIGN KEY (work_id) REFERENCES public.work(id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- PostgreSQL database dump complete
--
